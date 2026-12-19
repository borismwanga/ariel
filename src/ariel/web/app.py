"""FastAPI app: one-page chat UI, login, and a streaming chat endpoint (server-sent events)."""

import asyncio
import json
from pathlib import Path

import anthropic
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ariel.conversation.turn import Ariel, Event
from ariel.memory.store import Store
from ariel.router.claude import Reply
from ariel.web.auth import verify_password

STATIC = Path(__file__).parent / "static"
COOKIE = "ariel_session"


class Login(BaseModel):
    password: str


class Message(BaseModel):
    text: str
    deep: bool = False


def create_app(ariel: Ariel, store: Store, password_hash: str | None) -> FastAPI:
    app = FastAPI(title="Ariel", docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def signed_in(request: Request) -> None:
        if not store.valid_session(request.cookies.get(COOKIE)):
            raise HTTPException(401)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.post("/api/login")
    async def login(body: Login, request: Request, response: Response) -> dict:
        if not password_hash or not verify_password(body.password, password_hash):
            await asyncio.sleep(1)
            raise HTTPException(401)
        response.set_cookie(
            COOKIE, store.new_session(), max_age=30 * 24 * 3600, httponly=True, samesite="strict",
            secure=request.headers.get("x-forwarded-proto") == "https",
        )
        return {"ok": True}

    @app.get("/api/conversation", dependencies=[Depends(signed_in)])
    def conversation() -> dict:
        cid = store.current_conversation()
        return {"id": cid, "messages": store.transcript(cid)}

    @app.post("/api/conversation/new", dependencies=[Depends(signed_in)])
    def new_conversation() -> dict:
        return {"id": store.new_conversation()}

    @app.post("/api/chat", dependencies=[Depends(signed_in)])
    async def chat(body: Message) -> StreamingResponse:
        cid = store.current_conversation()

        async def events():
            try:
                async for item in ariel.turn(cid, body.text, channel="web", deep=body.deep):
                    if isinstance(item, Reply):
                        yield sse("done", {"model": item.model, "stop_reason": item.stop_reason,
                                           "effort": item.effort})
                    elif isinstance(item, Event):
                        yield sse(item.kind, item.data)
                    else:
                        yield sse("delta", {"text": item})
            except anthropic.APIError as e:
                yield sse("error", {"message": f"{type(e).__name__}: {getattr(e, 'message', e)}"})

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
