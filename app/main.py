from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from app.agent import router as agent_router
from app.api import ensure_test_login, router
from app.db import Base, Session, engine
from app.mcp_server import mcp, mcp_asgi
from app.rules import RuleError

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)  # creates new tables such as api_tokens
    with Session.begin() as db:
        ensure_test_login(db)
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Twiggy Genie", lifespan=lifespan)

@app.exception_handler(RuleError)
async def rule_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)

app.include_router(router)
app.include_router(agent_router)

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")

@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    return {"ok": True}

app.mount("/", mcp_asgi)  # serves POST /mcp
