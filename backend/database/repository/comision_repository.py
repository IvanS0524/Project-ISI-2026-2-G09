from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from backend.models.comision import Comision, ConfiguracionComision
from backend.models.enums import EstadoComision, EstadoConfiguracion
from backend.schemas.comision import ConfiguracionComisionCrear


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
    db: Session, datos: ConfiguracionComisionCrear
) -> ConfiguracionComision:
    """
    Crea una nueva regla de porcentaje de comisión por parte de un administrador.
    Si la nueva regla entra como 'ACTIVA', desactiva las anteriores en la misma transacción
    para garantizar que exista una única configuración vigente.
    """
    estado_valor = (
        datos.estado.value
        if isinstance(datos.estado, EstadoConfiguracion)
        else datos.estado
    )
    if estado_valor == EstadoConfiguracion.ACTIVA.value:
        db.query(ConfiguracionComision).filter(
            ConfiguracionComision.estado == EstadoConfiguracion.ACTIVA.value
        ).update(
            {ConfiguracionComision.estado: EstadoConfiguracion.INACTIVA.value},
            synchronize_session=False,
        )

    nueva_config = ConfiguracionComision(
        porcentaje=datos.porcentaje,
        fecha_inicio=datos.fecha_inicio,
        fecha_fin=datos.fecha_fin,
        estado=estado_valor,
        id_administrador=datos.id_administrador,
    )
    db.add(nueva_config)
    db.commit()
    db.refresh(nueva_config)
    return nueva_config


def crear_comision_viaje(
    db: Session,
    id_viaje: int,
    id_configuracion: int,
    porcentaje_aplicado: Decimal,
    estado: EstadoComision | str = EstadoComision.GENERADA.value,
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
    db.commit()
    db.refresh(nueva_comision)
    return nueva_comision


def obtener_comision_por_viaje(db: Session, id_viaje: int) -> Optional[Comision]:
    """Obtiene la comisión asociada a un viaje (relación 1:1), si existe."""
    return db.query(Comision).filter(Comision.id_viaje == id_viaje).first()


def listar_comisiones(db: Session) -> list[Comision]:
    """Lista todas las comisiones generadas para reportes administrativos."""
    return db.query(Comision).order_by(Comision.id_comision.asc()).all()