"""Run the local API and worker together."""

import asyncio
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.jobs import Worker
from app.main import app


@asynccontextmanager
async def lifespan(_: FastAPI):
    worker = Worker()
    try:
        await asyncio.to_thread(worker.start)
        yield
    finally:
        await asyncio.to_thread(worker.stop)


# The standalone app.main:app entry point remains API-only.
app.router.lifespan_context = lifespan


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, access_log=False)
