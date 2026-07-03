# FastAPI entry point.
# main.py stays small — it wires together routers and middleware only.
# All real logic lives in routes/ and services/.

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes.mentor import router as mentor_router
from app.routes.progress import router as progress_router

app = FastAPI(
    title="MentorAI",
    description="AI-powered coding mentor backed by Gemini",
    version="0.1.0",
)

# CORS middleware lets the Vite dev server (localhost:5173) talk to this API.
# In production, replace the wildcard origin with your real domain.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register route groups — to add new routers here as the API grows.
app.include_router(mentor_router, prefix="/api")
app.include_router(progress_router, prefix="/api")


@app.get("/health")
def health():
    """Quick liveness check — useful for deployment platforms."""
    return {"status": "ok"}
