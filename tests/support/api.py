"""`api_url` fixture: the real FastAPI app served by uvicorn in a thread, on the throwaway database."""
import asyncio
import socket
import threading
import time

import pytest
import uvicorn

from app.config import Settings
from app.main import create_app


@pytest.fixture
def api_url(db_url):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(Settings(database_url=db_url)),
                                           host="127.0.0.1", port=port, log_level="warning"))

    def serve():
        # psycopg async needs a selector loop (Windows defaults to proactor)
        loop = asyncio.SelectorEventLoop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(server.serve())

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "api did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)
