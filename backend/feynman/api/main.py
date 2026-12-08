import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from feynman.api.routes import courses, sims, study
from feynman.config import REPO_ROOT
from feynman.deps import get_deps

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")



@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_deps()  # create data dirs and run migrations
    yield


app = FastAPI(title="Feynman", lifespan=lifespan)
app.include_router(courses.router)
app.include_router(study.router)
app.include_router(sims.router)


@app.get("/api/health")
def health():
    deps = get_deps()
    return {
        "ok": True,
        "gemini_key_set": bool(deps.gemini_api_key),
        # A key from the environment wins over one saved in the app, so the app cannot replace it.
        "gemini_key_source": "env" if deps.settings.gemini_api_key else ("app" if deps.gemini_api_key else None),
        "models": {
            "tutor": deps.settings.tutor_model,
            "utility": deps.settings.utility_model,
            "cheap": deps.settings.cheap_model,
        },
    }


class KeyIn(BaseModel):
    key: str = Field(min_length=10, max_length=200)


@app.put("/api/settings/gemini-key")
def set_gemini_key(body: KeyIn):
    """Save a Gemini key from the app, after checking that Google accepts it (a free metadata call)."""
    deps = get_deps()
    if deps.settings.gemini_api_key:
        raise HTTPException(409, "A key is already set in the environment (.env); change it there.")
    key = body.key.strip()
    error = check_gemini_key(key, deps.settings.cheap_model) if deps._llm is None else None
    if error:
        raise HTTPException(400, error)
    deps.save_gemini_api_key(key)
    return health()


def check_gemini_key(key: str, model: str) -> str | None:
    from google import genai
    from google.genai import errors

    try:
        genai.Client(api_key=key).models.get(model=model)
    except errors.APIError as e:
        if getattr(e, "code", None) in (400, 401, 403):
            return "Google did not accept this key. Copy it again from AI Studio."
        return None  # the key may be fine (e.g. the model id changed); the first lesson will tell
    except Exception:
        return "Could not reach Google to check the key. Check the connection and try again."
    return None


# Serve the built frontend (frontend/dist) when present; in dev, Vite serves it and proxies /api.
_dist = REPO_ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        target = _dist / path
        if path and target.is_file() and Path(target).resolve().is_relative_to(_dist.resolve()):
            return FileResponse(target)
        return FileResponse(_dist / "index.html")
