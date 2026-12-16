"""Embedded FastAPI + WebSocket server for Online Jam & Restricted Work Laptop Mirroring."""
from __future__ import annotations

import asyncio
import mimetypes
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles


class SyncCompanionServer:
    def __init__(
        self,
        port: int,
        pin_getter: Callable[[], str],
        snapshot_getter: Callable[[], Dict[str, Any]],
        playlists_getter: Callable[[], List[Dict[str, Any]]],
        stream_info_getter: Callable[[str], Optional[Dict[str, Any]]],
        command_handler: Callable[[str, Dict[str, Any]], None],
        static_docs_dir: Optional[Path] = None,
    ) -> None:
        self.port = port
        self.pin_getter = pin_getter
        self.snapshot_getter = snapshot_getter
        self.playlists_getter = playlists_getter
        self.stream_info_getter = stream_info_getter
        self.command_handler = command_handler
        self.static_docs_dir = static_docs_dir

        self.app = FastAPI(title="AuraPlayer Online Sync & Jam Server")
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

        self._clients: Set[WebSocket] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server: Optional[uvicorn.Server] = None
        self._thread: Optional[threading.Thread] = None
        self.running = False

        self._register_routes()

    def _verify_pin(self, pin: str) -> None:
        if pin != self.pin_getter():
            raise HTTPException(status_code=403, detail="Invalid session PIN")

    def _register_routes(self) -> None:
        @self.app.get("/api/health")
        async def health():
            return {"status": "ok", "app": "AuraPlayer", "timestamp": time.time()}

        @self.app.get("/api/state")
        async def get_state(pin: str = Query(...)):
            self._verify_pin(pin)
            snap = self.snapshot_getter()
            snap["server_timestamp"] = time.time()
            return snap

        @self.app.get("/api/playlists")
        async def get_playlists(pin: str = Query(...)):
            self._verify_pin(pin)
            return {"playlists": self.playlists_getter()}

        @self.app.post("/api/control")
        async def control(request: Request, pin: str = Query(...)):
            self._verify_pin(pin)
            body = await request.json()
            action = str(body.get("action", ""))
            self.command_handler(action, body)
            return {"ok": True}

        @self.app.get("/api/stream/{track_id:path}")
        async def stream_track(track_id: str, request: Request, pin: str = Query(...)):
            self._verify_pin(pin)
            info = self.stream_info_getter(track_id)
            if not info:
                raise HTTPException(status_code=404, detail="Track stream unavailable")

            if info.get("type") == "local":
                file_path = Path(info["path"])
                if not file_path.exists():
                    raise HTTPException(status_code=404, detail="Local file missing")
                mime, _ = mimetypes.guess_type(str(file_path))
                return FileResponse(
                    path=str(file_path),
                    media_type=mime or "audio/flac",
                    filename=file_path.name,
                )

            remote_url = info.get("url", "")
            if not remote_url:
                raise HTTPException(status_code=502, detail="Could not resolve remote stream")

            forward_headers = dict(info.get("headers") or {})
            if "range" in request.headers:
                forward_headers["Range"] = request.headers["range"]

            async def _proxy_gen():
                async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
                    async with client.stream("GET", remote_url, headers=forward_headers) as resp:
                        async for chunk in resp.aiter_bytes(chunk_size=65536):
                            yield chunk

            return StreamingResponse(_proxy_gen(), media_type="audio/mp4")

        @self.app.websocket("/ws")
        async def websocket_endpoint(ws: WebSocket, pin: str = Query("")):
            if pin != self.pin_getter():
                await ws.close(code=4403)
                return
            await ws.accept()
            self._clients.add(ws)
            try:
                snap = self.snapshot_getter()
                snap["server_timestamp"] = time.time()
                await ws.send_json({"type": "state", "data": snap})

                while True:
                    msg = await ws.receive_json()
                    if msg.get("type") == "control":
                        self.command_handler(str(msg.get("action", "")), msg)
                    elif msg.get("type") == "ping":
                        await ws.send_json({"type": "pong", "server_timestamp": time.time()})
            except WebSocketDisconnect:
                pass
            except Exception:
                pass
            finally:
                self._clients.discard(ws)

        if self.static_docs_dir and self.static_docs_dir.exists():
            self.app.mount("/", StaticFiles(directory=str(self.static_docs_dir), html=True), name="companion")

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        config = uvicorn.Config(
            self.app,
            host="0.0.0.0",
            port=self.port,
            log_level="warning",
            loop="asyncio",
        )
        self._server = uvicorn.Server(config)
        self._loop.run_until_complete(self._server.serve())
        self.running = False

    def broadcast_state(self) -> None:
        if not self._loop or not self._clients:
            return
        snap = self.snapshot_getter()
        snap["server_timestamp"] = time.time()
        payload = {"type": "state", "data": snap}

        async def _send_all():
            stale = []
            for ws in list(self._clients):
                try:
                    await ws.send_json(payload)
                except Exception:
                    stale.append(ws)
            for ws in stale:
                self._clients.discard(ws)

        try:
            asyncio.run_coroutine_threadsafe(_send_all(), self._loop)
        except Exception:
            pass

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
        self.running = False

    @property
    def connected_count(self) -> int:
        return len(self._clients)

    @staticmethod
    def get_lan_ip() -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"
