import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .api import router
from .config import CORS_ORIGINS, LIVE_AUTOSTART
from .db import ensure_indexes, get_db
from .live import LiveRunner
from .state import State, load_models, load_nlp, save_nlp_if_unchanged

logging.basicConfig(level=logging.INFO)


class Hub:
    """Fan-out of live messages to connected browsers."""

    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def _send_all(self, msg: dict) -> None:
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except Exception:
                self.clients.discard(ws)

    def publish(self, msg: dict) -> None:
        """Thread-safe: callable from the live-simulation thread or API workers."""
        if self.loop and self.clients:
            asyncio.run_coroutine_threadsafe(self._send_all(msg), self.loop)


hub = Hub()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_indexes(get_db())
    load_nlp()
    load_models()
    hub.loop = asyncio.get_running_loop()
    State.publish = hub.publish
    State.live = LiveRunner(hub.publish)
    if LIVE_AUTOSTART:
        try:
            State.live.start()
        except RuntimeError as e:
            logging.warning("live feed not started: %s", e)
    yield
    State.live.stop()
    save_nlp_if_unchanged()  # keep templates learned while running


app = FastAPI(title="TVM/ATVM Early Warning Engine", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    hub.clients.add(ws)
    try:
        await ws.send_json({"type": "hello", "live": State.live.status() if State.live else None})
        while True:
            await ws.receive_text()  # keep-alive pings from the client
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(ws)
