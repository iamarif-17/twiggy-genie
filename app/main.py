from fastapi import FastAPI

app = FastAPI(title="Twiggy Genie")

@app.get("/health")
def health():
    return {"ok": True}
