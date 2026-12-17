from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError

from backend.routes import (
    busqueda_routes,
    comision_routes,
    usuario_routes,
    viaje_routes,
)

app = FastAPI(
    title="UnixDriver API",
    description=(
        "API REST para la búsqueda unificada, comparación y solicitud de servicios "
        "de transporte urbano en Cartagena de Indias (Uber, DiDi, inDrive)."
    ),
    version="1.0.0",
)

# Permitir peticiones desde el cliente móvil Android (Kotlin) y cliente web de escritorio
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
    """Endpoint raíz para comprobar que el servidor de UnixDriver está activo."""
    return {
        "sistema": "UnixDriver API",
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