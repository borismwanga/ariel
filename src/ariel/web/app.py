"""FastAPI app: one-page chat UI, login, and a streaming chat endpoint (server-sent events)."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import anthropic
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ariel.config import Settings
from ariel.conversation.context import CHANNELS
from ariel.conversation.turn import Ariel, Event, TurnUnfinished
from ariel.memory.memories import KINDS, SENSITIVITIES, STABILITIES, STATUSES
from ariel.memory.store import Store
from ariel.voice import MAX_AUDIO, VoiceError, live_session
from ariel.voice import hear as stt
from ariel.voice import speak as tts
from ariel.router.claude import Reply
from ariel.web.auth import verify_password

log = logging.getLogger(__name__)

STATIC = Path(__file__).parent / "static"
COOKIE = "ariel_session"


class Login(BaseModel):
    password: str


class Message(BaseModel):
    text: str
    deep: bool = False
    channel: str = "web"  # web · web-voice · spoken · voice-typed (see conversation/context.py CHANNELS)


class Speak(BaseModel):
    text: str
    previous: str = ""


class MemoryIn(BaseModel):
    content: str
    kind: str = "semantic"
    stability: str = "stable"
    sensitivity: str = "normal"
    tags: list[str] = []


class MemoryEdit(BaseModel):
    content: str | None = None
    kind: str | None = None
    stability: str | None = None
    sensitivity: str | None = None
    tags: list[str] | None = None


def check_choices(m: MemoryIn | MemoryEdit) -> None:
    for value, allowed in ((m.kind, KINDS), (m.stability, STABILITIES), (m.sensitivity, SENSITIVITIES)):
        if value is not None and value not in allowed:
            raise HTTPException(422, f"{value!r} must be one of {allowed}")


EPISODE_CHECK = 5 * 60
INITIATIVE_CHECK = 5 * 60


def create_app(ariel: Ariel, store: Store, password_hash: str | None, episodes=None, initiative=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def diary():  # turn conversations that have gone quiet into diary entries (M4)
            while True:
                await asyncio.sleep(EPISODE_CHECK)
                try:
                    await episodes.run_due()
                except Exception as e:
                    log.warning("episode loop: %r", e)
        async def puck():  # the morning brief and nudges to the phone (D6)
            while True:
                await asyncio.sleep(INITIATIVE_CHECK)
                try:
                    for n in await initiative.tick():
                        log.info("sent %s %s", n["kind"], n["key"])
                except Exception as e:
                    log.warning("initiative loop: %r", e)
        async def lab():  # copy Sol's alerts from Thebe before its 12-hour cache forgets them
            while True:
                try:
                    if (n := await asyncio.to_thread(ariel.homelab.sync)):
                        log.info("homelab: %d new events", n)
                except Exception as e:
                    log.warning("homelab loop: %r", e)
                await asyncio.sleep(INITIATIVE_CHECK)
        tasks = [asyncio.create_task(job()) for job, on in
                 ((diary, episodes), (puck, initiative), (lab, getattr(ariel, "homelab", None))) if on]
        yield
        for task in tasks:
            task.cancel()

    app = FastAPI(title="Ariel", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.exception_handler(ValueError)
    async def invalid(request: Request, e: ValueError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=422)

    def signed_in(request: Request) -> None:
        if not store.valid_session(request.cookies.get(COOKIE)):
            raise HTTPException(401)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    # the OrreryOS look: which machine Ariel runs on (the host code in the headers) and the default palette.
    # Public: the login page is styled before signing in, and neither value is private.
    @app.get("/api/ui")
    def ui() -> dict:
        settings = Settings.from_env()
        return {"host": settings.host_code, "palette": settings.palette}

    @app.post("/api/speak", dependencies=[Depends(signed_in)])
    async def speak(body: Speak) -> Response:
        """One sentence of Ariel's reply as MP3 (her ElevenLabs voice). The key never reaches the browser."""
        text = body.text.strip()
        if not text:
            raise HTTPException(422, "nothing to say")
        try:
            audio = await asyncio.to_thread(tts, ariel.settings, text, body.previous)
        except VoiceError as e:
            raise HTTPException(502, str(e))
        return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/hear", dependencies=[Depends(signed_in)])
    async def hear(request: Request) -> dict:
        """One push-to-talk recording (the raw audio as the body) → {"text", "language"} via Scribe."""
        if int(request.headers.get("content-length") or 0) > MAX_AUDIO:
            raise HTTPException(413, "recording too long")
        audio = await request.body()
        try:
            return await asyncio.to_thread(stt, audio, request.headers.get("content-type", "audio/webm"))
        except VoiceError as e:
            raise HTTPException(502, str(e))

    @app.post("/api/hear/live", dependencies=[Depends(signed_in)])
    async def hear_live() -> dict:
        """Conversation mode: a Scribe realtime URL with a single-use token (the key stays on Uranus)."""
        try:
            return await asyncio.to_thread(live_session)
        except VoiceError as e:
            raise HTTPException(502, str(e))

    @app.get("/voice")
    def voice_page() -> FileResponse:
        return FileResponse(STATIC / "voice.html")

    @app.get("/api/status", dependencies=[Depends(signed_in)])
    def status() -> dict:
        """For the /status command: what Ariel runs on, and what waits on the Memory page."""
        s = ariel.settings
        return {"chat_model": s.chat_model, "chat_effort": s.chat_effort, "deep_model": s.deep_model,
                "host": s.host_code, "memories": len(ariel.memory.all()),
                "projects": len(ariel.work.projects(("active",))), "tasks": len(ariel.work.tasks()),
                "proposed": len(ariel.memory.all(statuses=("proposed",))),
                "reviews": len(ariel.memory.open_reviews())}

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
                channel = body.channel if body.channel in CHANNELS else "web"
                async for item in ariel.turn(cid, body.text, channel=channel, deep=body.deep):
                    if isinstance(item, Reply):
                        yield sse("done", {"model": item.model, "stop_reason": item.stop_reason,
                                           "effort": item.effort})
                    elif isinstance(item, Event):
                        yield sse(item.kind, item.data)
                    else:
                        yield sse("delta", {"text": item})
            except anthropic.APIError as e:
                yield sse("error", {"message": f"{type(e).__name__}: {getattr(e, 'message', e)}"})
            except TurnUnfinished as e:
                yield sse("error", {"message": f"Ariel didn't finish ({e})"})

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # memory inspector (M3)

    memory = ariel.memory

    @app.get("/memory")
    def memory_page() -> FileResponse:
        return FileResponse(STATIC / "memory.html")

    @app.get("/api/memories", dependencies=[Depends(signed_in)])
    def memories(status: str = "active", q: str = "") -> list[dict]:
        statuses = tuple(s for s in status.split(",") if s in STATUSES) or ("active",)
        if q.strip():
            return memory.search(q, k=50, statuses=statuses, travels=SENSITIVITIES, max_distance=0.68)
        return list(reversed(memory.all(statuses=statuses)))

    @app.get("/api/memories/summary", dependencies=[Depends(signed_in)])
    def summary() -> dict:
        return {"proposed": len(memory.all(statuses=("proposed",))), "reviews": len(memory.open_reviews())}

    @app.get("/api/reviews", dependencies=[Depends(signed_in)])
    def reviews() -> list[dict]:
        return memory.open_reviews()

    @app.post("/api/reviews/{rid}/resolve", dependencies=[Depends(signed_in)])
    def resolve(rid: int) -> dict:
        if not memory.resolve_review(rid):
            raise HTTPException(404)
        return {"resolved": rid}

    @app.get("/api/memories/feed", dependencies=[Depends(signed_in)])
    def feed() -> list[dict]:
        return memory.feed(60)

    @app.get("/api/memories/{mid}/source", dependencies=[Depends(signed_in)])
    def source(mid: int) -> dict:
        """Where a memory came from: its evidence and the conversation exchange closest in time."""
        m = memory.get(mid)
        if not m:
            raise HTTPException(404)
        cid = m["source"].rsplit(":", 1)[-1]
        exchange = []
        if m["source"] != "manual" and cid.isdigit():
            lines = store.transcript(int(cid))
            users = [i for i, line in enumerate(lines) if line["role"] == "user"]
            if users:
                i = min(users, key=lambda j: abs(lines[j]["at"] - m["created_at"]))
                exchange = lines[i:i + 2]
        return {"memory": m, "exchange": exchange}

    @app.post("/api/memories", dependencies=[Depends(signed_in)])
    def add_memory(body: MemoryIn) -> dict:
        check_choices(body)
        return memory.get(memory.add(body.content, body.kind, body.stability, body.sensitivity, body.tags))

    @app.patch("/api/memories/{mid}", dependencies=[Depends(signed_in)])
    def edit_memory(mid: int, body: MemoryEdit) -> dict:
        check_choices(body)
        if not memory.edit(mid, **body.model_dump()):
            raise HTTPException(404)
        return memory.get(mid)

    @app.post("/api/memories/{mid}/{action}", dependencies=[Depends(signed_in)])
    def act(mid: int, action: str) -> dict:
        handlers = {"approve": memory.approve, "reject": memory.reject, "confirm": memory.confirm}
        if action not in handlers:
            raise HTTPException(404)
        if not handlers[action](mid):
            raise HTTPException(409, f"m{mid} can't be {action}d in its current state")
        return memory.get(mid)

    @app.delete("/api/memories/{mid}", dependencies=[Depends(signed_in)])
    def delete_memory(mid: int) -> dict:
        if not memory.delete(mid):
            raise HTTPException(404)
        return {"deleted": mid}

    # projects and tasks (V1); bad input raises WorkError (a ValueError) → 422 with the reason

    work = ariel.work

    @app.get("/work")
    def work_page() -> FileResponse:
        return FileResponse(STATIC / "work.html")

    @app.get("/api/work", dependencies=[Depends(signed_in)])
    def work_all(finished: bool = False) -> dict:
        statuses = ("active", "paused", "done", "dropped") if finished else ("active", "paused")
        projects = work.projects(statuses)
        for p in projects:
            p["tasks"] = work.tasks(project_id=p["id"])
            p["log"] = work.log(p["id"], limit=5)
        return {"projects": projects, "loose": [t for t in work.tasks() if not t["project_id"]]}

    @app.post("/api/projects", dependencies=[Depends(signed_in)])
    def add_project(body: dict) -> dict:
        fields = {k: v for k, v in body.items() if k != "name"}
        return work.project(work.create_project(body.get("name", ""), **fields))

    @app.patch("/api/projects/{pid}", dependencies=[Depends(signed_in)])
    def edit_project(pid: int, body: dict) -> dict:
        body.pop("source", None); body.pop("id", None)
        note = body.pop("note", "") or ""
        return work.update_project(pid, note=note, note_kind=body.pop("note_kind", "progress"), **body)

    @app.delete("/api/projects/{pid}", dependencies=[Depends(signed_in)])
    def remove_project(pid: int) -> dict:
        if not work.delete_project(pid):
            raise HTTPException(404)
        return {"deleted": pid}

    @app.post("/api/tasks", dependencies=[Depends(signed_in)])
    def add_task(body: dict) -> dict:
        fields = {k: v for k, v in body.items() if k not in ("title", "project")}
        return work.task(work.add_task(body.get("title", ""), body.get("project"), **fields))

    @app.patch("/api/tasks/{tid}", dependencies=[Depends(signed_in)])
    def edit_task(tid: int, body: dict) -> dict:
        body.pop("source", None); body.pop("id", None)
        return work.update_task(tid, **body)

    @app.delete("/api/tasks/{tid}", dependencies=[Depends(signed_in)])
    def remove_task(tid: int) -> dict:
        if not work.delete_task(tid):
            raise HTTPException(404)
        return {"deleted": tid}

    return app


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
