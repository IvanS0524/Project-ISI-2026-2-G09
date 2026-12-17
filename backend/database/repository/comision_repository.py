from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import case
from sqlalchemy.orm import Session, joinedload

from backend.models.busqueda import Oferta
from backend.models.comision import Comision, ConfiguracionComision
from backend.models.enums import EstadoComision, EstadoConfiguracion
from backend.models.viaje import Viaje


def obtener_configuracion_activa(
    db: Session,
) -> Optional[ConfiguracionComision]:
    """Obtiene la configuración de comisión vigente con estado 'ACTIVA'."""
    return (
        db.query(ConfiguracionComision)
        .filter(ConfiguracionComision.estado == EstadoConfiguracion.ACTIVA.value)
        .order_by(ConfiguracionComision.id_configuracion.desc())
        .first()
    )


def listar_configuraciones(db: Session) -> list[ConfiguracionComision]:
    """Lista todo el historial de configuraciones de comisión."""
    return (
        db.query(ConfiguracionComision)
        .order_by(ConfiguracionComision.id_configuracion.desc())
        .all()
    )


def listar_configuraciones_comision(
    db: Session,
) -> list[ConfiguracionComision]:
    """Lista todo el historial de configuraciones de comisión ordenado por id_configuracion descendente."""
    return listar_configuraciones(db)


def crear_configuracion_comision(
    db: Session,
    *,
    porcentaje: Decimal,
    fecha_inicio: datetime,
    id_administrador: int,
    fecha_fin: Optional[datetime] = None,
    estado: EstadoConfiguracion | str = EstadoConfiguracion.ACTIVA.value,
    commit: bool = True,
) -> ConfiguracionComision:
    """
    Crea una nueva regla de porcentaje de comisión por parte de un administrador.
    Si la nueva regla entra como 'ACTIVA', desactiva las anteriores fijando su fecha_fin
    en la misma transacción para garantizar una única configuración vigente.
    """
    estado_valor = (
        estado.value if isinstance(estado, EstadoConfiguracion) else estado
    )
    if estado_valor == EstadoConfiguracion.ACTIVA.value:
        fecha_cierre = fecha_inicio or datetime.now(timezone.utc).replace(tzinfo=None)
        db.query(ConfiguracionComision).filter(
            ConfiguracionComision.estado == EstadoConfiguracion.ACTIVA.value
        ).update(
            {
                ConfiguracionComision.estado: EstadoConfiguracion.INACTIVA.value,
                ConfiguracionComision.fecha_fin: case(
                    (ConfiguracionComision.fecha_inicio > fecha_cierre, ConfiguracionComision.fecha_inicio),
                    else_=fecha_cierre,
                ),
            },
            synchronize_session=False,
        )

    nueva_config = ConfiguracionComision(
        porcentaje=porcentaje,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        estado=estado_valor,
        id_administrador=id_administrador,
    )
    db.add(nueva_config)
    if commit:
        db.commit()
        db.refresh(nueva_config)
    else:
        db.flush()
    return nueva_config


def crear_comision_viaje(
    db: Session,
    id_viaje: int,
    id_configuracion: int,
    porcentaje_aplicado: Decimal,
    estado: EstadoComision | str = EstadoComision.GENERADA.value,
    commit: bool = True,
) -> Comision:
    """Registra la comisión asociada a un viaje (sin almacenar monto redundante)."""
    estado_valor = estado.value if isinstance(estado, EstadoComision) else estado
    nueva_comision = Comision(
        id_viaje=id_viaje,
        id_configuracion=id_configuracion,
        porcentaje_aplicado=porcentaje_aplicado,
        estado=estado_valor,
    )
    db.add(nueva_comision)
    if commit:
        db.commit()
        db.refresh(nueva_comision)
    else:
        db.flush()
    return nueva_comision


def obtener_comision_por_viaje(db: Session, id_viaje: int) -> Optional[Comision]:
    """Obtiene la comisión asociada a un viaje (relación 1:1), si existe."""
    return db.query(Comision).filter(Comision.id_viaje == id_viaje).first()


def listar_comisiones(db: Session) -> list[Comision]:
    """Lista todas las comisiones generadas cargando sus relaciones para evitar consultas N+1."""
    return (
        db.query(Comision)
        .options(
            joinedload(Comision.configuracion),
            joinedload(Comision.viaje)
            .joinedload(Viaje.oferta)
            .joinedload(Oferta.plataforma),
            joinedload(Comision.viaje)
            .joinedload(Viaje.oferta)
            .joinedload(Oferta.conductor),
            joinedload(Comision.viaje)
            .joinedload(Viaje.oferta)
            .joinedload(Oferta.vehiculo),
            joinedload(Comision.viaje)
            .joinedload(Viaje.oferta)
            .joinedload(Oferta.busqueda),
        )
        .order_by(Comision.id_comision.asc())
        .all()
    )


def confirmar_transaccion(db: Session, *objetos: object) -> None:
    """Confirma la transacción actual y refresca los objetos indicados."""
    if db is None:
        return
    db.commit()
    for obj in objetos:
        if obj is not None:
            db.refresh(obj)


def revertir_transaccion(db: Session) -> None:
    """Revierte la transacción actual ante un error en operaciones compuestas."""
    if db is None:
        return
    db.rollback()