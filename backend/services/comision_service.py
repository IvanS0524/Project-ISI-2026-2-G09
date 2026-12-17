from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.database.repository import comision_repository, usuario_repository
from backend.models.comision import Comision, ConfiguracionComision
from backend.models.enums import RolId
from backend.schemas.comision import ConfiguracionComisionCrear


def _normalizar_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Normaliza cualquier datetime con tzinfo a UTC naive para comparaciones y PostgreSQL."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def obtener_configuracion_vigente(db: Session) -> ConfiguracionComision:
    """Obtiene la configuración de comisión actualmente ACTIVA."""
    config = comision_repository.obtener_configuracion_activa(db)
    if not config:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe ninguna configuración de comisión activa actualmente.",
        )
    return config


def crear_nueva_configuracion(
    db: Session, datos: ConfiguracionComisionCrear
) -> ConfiguracionComision:
    """
    Caso de Uso Administrador: Registra una nueva regla de comisión.
    Si la nueva regla entra como 'ACTIVA', desactiva las anteriores automáticamente.
    """
    if datos.id_administrador is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debe especificarse el administrador responsable.",
        )

    admin = usuario_repository.obtener_por_id(db, datos.id_administrador)
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario administrador indicado no existe.",
        )

    if admin.id_rol != RolId.ADMINISTRADOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un usuario con rol ADMINISTRADOR puede configurar comisiones.",
        )

    fecha_inicio = _normalizar_utc_naive(datos.fecha_inicio)
    fecha_fin = _normalizar_utc_naive(datos.fecha_fin)

    if fecha_fin is not None and fecha_inicio is not None and fecha_fin < fecha_inicio:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha de fin no puede ser anterior a la fecha de inicio.",
        )

    try:
        nueva_config = comision_repository.crear_configuracion_comision(
            db,
            porcentaje=datos.porcentaje,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            estado=datos.estado,
            id_administrador=datos.id_administrador,
            commit=False,
        )
        comision_repository.confirmar_transaccion(db, nueva_config)
        return nueva_config
    except HTTPException:
        comision_repository.revertir_transaccion(db)
        raise
    except Exception:
        comision_repository.revertir_transaccion(db)
        raise


def listar_todas_las_comisiones(db: Session) -> list[Comision]:
    """Lista todas las comisiones generadas por los viajes para reportes administrativos."""
    return comision_repository.listar_comisiones(db)


def listar_historial_configuraciones(
    db: Session,
) -> list[ConfiguracionComision]:
    """Lista el historial completo de configuraciones de porcentaje de comisión."""
    return comision_repository.listar_configuraciones_comision(db)