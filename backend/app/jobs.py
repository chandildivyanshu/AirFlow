import logging
import threading
from datetime import UTC, datetime

from dbos import DBOS, Queue, SetWorkflowID
from sqlalchemy import select, text

from app.composio_catalog import CHECK_INTERVAL_SECONDS, refresh_catalog
from app.config import get_settings
from app.db import SessionLocal, engine
from app.models import Job
from app.runtime import advance_run, checkpoint_store

logger = logging.getLogger(__name__)
run_queue = Queue("workflow-runs", concurrency=4, polling_interval_sec=0.5)
_lifecycle_lock = threading.Lock()
_active_worker: "Worker | None" = None
_WORKER_LOCK_ID = 729104611


@DBOS.step(name="advance_graph")
def advance_graph(run_id: str, kind: str) -> None:
    advance_run(run_id, kind)


@DBOS.workflow(name="advance_run")
def advance_job(run_id: str, kind: str) -> None:
    # LangGraph owns node routing and checkpoints. DBOS owns job recovery.
    advance_graph(run_id, kind)


def dispatch_one() -> bool:
    """Deliver one committed outbox entry. A stable DBOS ID handles crash retries."""
    with SessionLocal.begin() as session:
        job = session.scalar(
            select(Job)
            .where(Job.status == "pending")
            .order_by(Job.created_at, Job.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            return False
        with SetWorkflowID(job.id):
            run_queue.enqueue(advance_job, job.run_id, job.kind)
        job.status = "dispatched"
        job.dispatched_at = datetime.now(UTC)
        return True


class Worker:
    """Own the DBOS runtime and outbox dispatcher for one application process."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._catalog_thread: threading.Thread | None = None
        self._connection = None

    def _dispatch(self) -> None:
        while not self._stop.is_set():
            try:
                if not dispatch_one():
                    self._stop.wait(0.5)
            except Exception as exc:
                # Keep the outbox pending for retry and avoid logging connection secrets.
                logger.warning("Job dispatch failed (%s); retrying", type(exc).__name__)
                self._stop.wait(2)

    def _refresh_catalog(self) -> None:
        while not self._stop.is_set():
            try:
                refresh_catalog(self._stop)
            except Exception as exc:
                # Database and provider errors can contain secrets.
                logger.warning("Catalog refresh failed (%s); retrying", type(exc).__name__)
            self._stop.wait(CHECK_INTERVAL_SECONDS)

    def start(self) -> None:
        global _active_worker
        with _lifecycle_lock:
            if _active_worker is self:
                return
            if _active_worker is not None:
                raise RuntimeError("A worker is already running in this process.")
            connection = engine.connect()
            acquired = False
            dbos_created = False
            try:
                # A session lock prevents a second standalone or embedded worker.
                acquired = connection.scalar(
                    text("SELECT pg_try_advisory_lock(:id)"), {"id": _WORKER_LOCK_ID}
                )
                connection.commit()
                if not acquired:
                    raise RuntimeError("Another platform worker is already running.")
                # Framework tables are separate from business tables managed by Alembic.
                with checkpoint_store() as saver:
                    saver.setup()
                DBOS(
                    config={
                        "name": "agent-execution-platform",
                        "system_database_url": get_settings().database_url,
                        "application_version": "v1",
                        "run_admin_server": False,
                        "enable_otlp": False,
                    }
                )
                dbos_created = True
                DBOS.launch()
                self._stop.clear()
                self._thread = threading.Thread(
                    target=self._dispatch, name="outbox-dispatcher", daemon=True
                )
                self._thread.start()
                self._catalog_thread = threading.Thread(
                    target=self._refresh_catalog, name="composio-catalog", daemon=True
                )
                self._catalog_thread.start()
                self._connection = connection
                _active_worker = self
            except BaseException:
                self._stop.set()
                if self._thread is not None and self._thread.is_alive():
                    self._thread.join(timeout=15)
                if self._catalog_thread is not None and self._catalog_thread.is_alive():
                    self._catalog_thread.join()
                try:
                    if dbos_created:
                        DBOS.destroy()
                finally:
                    self._release_connection(connection, acquired)
                raise

    @staticmethod
    def _release_connection(connection, acquired: bool) -> None:
        try:
            if acquired:
                connection.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _WORKER_LOCK_ID})
                connection.commit()
        except Exception as exc:
            logger.warning("Worker lock release failed (%s)", type(exc).__name__)
            connection.invalidate()
        finally:
            connection.close()

    def stop(self) -> None:
        global _active_worker
        with _lifecycle_lock:
            if _active_worker is not self:
                return
            self._stop.set()
            try:
                if self._thread is not None:
                    self._thread.join(timeout=15)
                if self._catalog_thread is not None:
                    # The fetch checks for shutdown between provider pages.
                    self._catalog_thread.join()
                DBOS.destroy(workflow_completion_timeout_sec=30)
            finally:
                if self._connection is not None:
                    self._release_connection(self._connection, True)
                self._connection = None
                self._thread = None
                self._catalog_thread = None
                _active_worker = None


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    worker = Worker()
    try:
        worker.start()
        while not worker._stop.wait(1):
            pass
    except KeyboardInterrupt:
        pass
    finally:
        worker.stop()


if __name__ == "__main__":
    main()
