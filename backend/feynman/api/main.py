import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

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
        "gemini_key_set": bool(deps.settings.gemini_api_key),
        "models": {
            "tutor": deps.settings.tutor_model,
            "utility": deps.settings.utility_model,
            "cheap": deps.settings.cheap_model,
        },
    }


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
