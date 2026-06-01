from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send


class CharsetMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response: Response = await call_next(request)
        ct = response.headers.get("content-type", "")
        if ct == "application/json":
            response.headers["content-type"] = "application/json; charset=utf-8"
        return response

from app.core.database import engine, Base
from app.api import auth, config, components, builds, admin

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="PC Configurator API",
    description="API for PC configuration selection based on user criteria",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(CharsetMiddleware)

app.include_router(auth.router)
app.include_router(config.router)
app.include_router(components.router)
app.include_router(builds.router)
app.include_router(admin.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}
