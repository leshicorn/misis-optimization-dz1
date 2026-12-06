import time

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import pages
from .config import settings

app = FastAPI(title="Клиника: запись на приём")
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key,
                   session_cookie="dz1_session", max_age=86400)

templates = Jinja2Templates(directory="app/templates")
pages.templates = templates

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.middleware("http")
async def response_time(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Response-Time-ms"] = "%.1f" % (
        (time.perf_counter() - started) * 1000)
    return response


app.include_router(pages.router)
