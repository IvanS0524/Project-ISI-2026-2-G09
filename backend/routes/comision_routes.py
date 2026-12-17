from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database.conexion import get_db
from backend.models.usuario import Usuario
from backend.schemas.comision import (
    ComisionRespuesta,
    ConfiguracionComisionCrear,
    ConfiguracionComisionRespuesta,
)
from backend.services import auth_security, comision_service

router = APIRouter(
    prefix="/comisiones", tags=["Comisiones (Administración)"]
)


@router.get(
    "/configuracion/activa",
    response_model=ConfiguracionComisionRespuesta,
    status_code=status.HTTP_200_OK,
    summary="Consultar la configuración de comisión vigente",
)
def obtener_configuracion_vigente(db: Session = Depends(get_db)):
    """Devuelve la regla de porcentaje de comisión que se encuentra actualmente en estado 'ACTIVA'."""
    return comision_service.obtener_configuracion_vigente(db)


@router.get(
    "/configuracion/historial",
    response_model=list[ConfiguracionComisionRespuesta],
    status_code=status.HTTP_200_OK,
    summary="Consultar historial de configuraciones de comisión (Administrador)",
)
def listar_historial_configuraciones(
    db: Session = Depends(get_db),
    current_admin: Usuario = Depends(auth_security.require_admin),
):
    """Devuelve todas las configuraciones de porcentaje de comisión ordenadas de la más reciente a la más antigua."""
    return comision_service.listar_historial_configuraciones(db)


@router.post(
    "/configuracion",
    response_model=ConfiguracionComisionRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una nueva configuración de comisión (Administrador)",
)
def configurar_comision(
    datos: ConfiguracionComisionCrear,
    db: Session = Depends(get_db),
    current_admin: Usuario = Depends(auth_security.require_admin),
):
    """Permite al ADMINISTRADOR autenticado registrar un nuevo porcentaje de comisión."""
    datos_seguros = datos.model_copy(
        update={"id_administrador": current_admin.id_usuario}
    )
    return comision_service.crear_nueva_configuracion(db, datos_seguros)


@router.get(
    "/",
    response_model=list[ComisionRespuesta],
    status_code=status.HTTP_200_OK,
    summary="Listar todas las comisiones generadas con monto calculado",
)
def listar_comisiones_generadas(
    db: Session = Depends(get_db),
    current_admin: Usuario = Depends(auth_security.require_admin),
):
    """Devuelve el listado de comisiones por viaje incluyendo el cálculo dinámico de 'monto_calculado'."""
    return comision_service.listar_todas_las_comisiones(db)