from contextlib import contextmanager
from importlib import import_module
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import app.jobs as jobs
from app.main import app


def test_embedded_lifespan_starts_and_stops_worker(monkeypatch):
    original_lifespan = app.router.lifespan_context
    entry = import_module("main")
    worker = MagicMock()
    monkeypatch.setattr(entry, "Worker", lambda: worker)
    try:
        with TestClient(entry.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)):
            worker.start.assert_called_once_with()
            worker.stop.assert_not_called()
        worker.stop.assert_called_once_with()
    finally:
        app.router.lifespan_context = original_lifespan


def test_worker_is_singleton_and_releases_lock(monkeypatch):
    connection = MagicMock()
    connection.scalar.return_value = True
    engine = MagicMock()
    engine.connect.return_value = connection
    dbos = MagicMock()

    @contextmanager
    def checkpoint_store():
        yield MagicMock()

    monkeypatch.setattr(jobs, "engine", engine)
    monkeypatch.setattr(jobs, "DBOS", dbos)
    monkeypatch.setattr(jobs, "checkpoint_store", checkpoint_store)
    monkeypatch.setattr(jobs, "dispatch_one", lambda: False)
    worker = jobs.Worker()
    try:
        worker.start()
        worker.start()
        with pytest.raises(RuntimeError, match="already running"):
            jobs.Worker().start()
        dbos.launch.assert_called_once_with()
    finally:
        worker.stop()
    dbos.destroy.assert_called_once_with(workflow_completion_timeout_sec=30)
    connection.execute.assert_called_once()
    connection.close.assert_called_once()
    worker.stop()


def test_worker_rejects_another_process_lock(monkeypatch):
    connection = MagicMock()
    connection.scalar.return_value = False
    engine = MagicMock()
    engine.connect.return_value = connection
    dbos = MagicMock()
    monkeypatch.setattr(jobs, "engine", engine)
    monkeypatch.setattr(jobs, "DBOS", dbos)
    with pytest.raises(RuntimeError, match="Another platform worker"):
        jobs.Worker().start()
    dbos.launch.assert_not_called()
    connection.close.assert_called_once()


def test_worker_cleans_up_failed_start(monkeypatch):
    connection = MagicMock()
    connection.scalar.return_value = True
    engine = MagicMock()
    engine.connect.return_value = connection
    dbos = MagicMock()
    dbos.launch.side_effect = RuntimeError("startup failed")

    @contextmanager
    def checkpoint_store():
        yield MagicMock()

    monkeypatch.setattr(jobs, "engine", engine)
    monkeypatch.setattr(jobs, "DBOS", dbos)
    monkeypatch.setattr(jobs, "checkpoint_store", checkpoint_store)
    with pytest.raises(RuntimeError, match="startup failed"):
        jobs.Worker().start()
    dbos.destroy.assert_called_once_with()
    connection.execute.assert_called_once()
    connection.close.assert_called_once()
