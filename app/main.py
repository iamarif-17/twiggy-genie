from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api import router
from app.db import Base, engine

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)  # creates new tables such as api_tokens
    yield

app = FastAPI(title="Twiggy Genie", lifespan=lifespan)
app.include_router(router)

@app.get("/health")
def health():
    return {"ok": True}
