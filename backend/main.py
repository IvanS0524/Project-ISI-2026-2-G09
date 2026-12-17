import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from backend.database.conexion import get_db
from backend.routes import (
    busqueda_routes,
    comision_routes,
    usuario_routes,
    viaje_routes,
)

load_dotenv(Path(__file__).resolve().parent / ".env")

DEFAULT_CORS_ORIGINS: list[str] = [
    "http://localhost",
    "https://localhost",
    "capacitor://localhost",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://ivans0524.github.io",
]


def obtener_cors_origins() -> list[str]:
    """Obtiene la lista explícita de orígenes CORS permitidos (nunca '*')."""
    crudo = (os.getenv("CORS_ORIGINS") or "").strip()
    if not crudo:
        return list(DEFAULT_CORS_ORIGINS)
    origenes = [o.strip() for o in crudo.split(",") if o.strip() and o.strip() != "*"]
    return origenes if origenes else list(DEFAULT_CORS_ORIGINS)


app = FastAPI(
    title="UniX Driver API",
    description=(
        "API REST para la búsqueda unificada, comparación y solicitud de servicios "
        "de transporte urbano en Cartagena de Indias (Uber, DiDi, inDrive)."
    ),
    version="1.0.0",
)

# Permitir peticiones únicamente desde orígenes explícitos (web y Capacitor)
app.add_middleware(
    CORSMiddleware,
    allow_origins=obtener_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

# Registro de routers por módulo de dominio
app.include_router(usuario_routes.router)
app.include_router(busqueda_routes.router)
app.include_router(viaje_routes.router)
app.include_router(comision_routes.router)


@app.exception_handler(IntegrityError)
async def manejar_error_integridad(request: Request, exc: IntegrityError):
    """Traduce violaciones de integridad de PostgreSQL/SQLAlchemy a HTTP 409 Conflict."""
    return JSONResponse(
        status_code=409,
        content={"detail": "Conflicto de integridad con los datos existentes."},
    )


@app.exception_handler(DataError)
async def manejar_error_datos(request: Request, exc: DataError):
    """Traduce errores de tipo/rango de datos en SQLAlchemy a HTTP 422 Unprocessable Entity."""
    return JSONResponse(
        status_code=422,
        content={"detail": "Los datos enviados exceden el formato o rango permitido."},
    )


@app.get("/", tags=["Estado del Sistema"])
def verificar_estado_api():
    """Endpoint raíz para comprobar que el servidor de UniX Driver está activo."""
    return {
        "sistema": "UniX Driver API",
        "estado": "OPERATIVO",
        "ciudad": "Cartagena de Indias, Colombia",
        "documentacion": "/docs",
    }


@app.get("/health", tags=["Estado del Sistema"])
def verificar_salud_api():
    """Endpoint de salud (healthcheck) para clientes móviles, Docker y despliegue."""
    return {
        "status": "ok",
        "service": "UniX Driver API",
    }


@app.get("/ready", tags=["Estado del Sistema"])
def verificar_disponibilidad_bd(db: Session = Depends(get_db)):
    """Endpoint de readiness que verifica conectividad activa con la base de datos."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Base de datos no disponible.",
        ) from exc
    return {
        "status": "ready",
        "database": "ok",
    }