"""The FastAPI application. Start with:  uvicorn app.main:app --reload   (from the backend folder)

Request path: Uvicorn -> FastAPI -> router -> dependencies (DB session, login, role) -> Pydantic validation
              -> endpoint -> service (business rules) -> database -> JSON response.
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.database import Base, engine
from app.errors import AppError
from app.routes import admin_routes, ai_routes, auth_routes, buying_routes, workflow_routes

log = logging.getLogger("procurehub")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # on startup: create missing tables (no migrations needed for this project)
    yield


app = FastAPI(title="ProcureHub API", version="1.0", lifespan=lifespan,
              description="B2B procurement portal. Prices, budgets and approvals are computed by code; AI only assists.")

# The React dev server runs on another port, so allow it to call the API
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(AppError)
async def handle_app_error(_: Request, err: AppError):
    # every business error becomes {"error": {"code", "message"}} with the right HTTP status
    return JSONResponse(status_code=err.status_code, content={"error": {"code": err.code, "message": err.message}})


@app.exception_handler(RequestValidationError)
async def handle_validation(_: Request, err: RequestValidationError):
    first = err.errors()[0]
    where = ".".join(str(p) for p in first["loc"] if p != "body")
    return JSONResponse(status_code=422, content={"error": {"code": "VALIDATION_ERROR",
                                                            "message": f"{where}: {first['msg']}"}})


@app.exception_handler(Exception)
async def handle_unexpected(_: Request, err: Exception):
    log.exception("Unexpected error")  # details stay in the server log only
    return JSONResponse(status_code=500, content={"error": {"code": "SERVER_ERROR",
                                                            "message": "Something went wrong. Please try again."}})


@app.get("/api/health")
def health():
    return {"status": "ok"}


for r in (auth_routes.router, buying_routes.router, workflow_routes.router, ai_routes.router, admin_routes.router):
    app.include_router(r)
