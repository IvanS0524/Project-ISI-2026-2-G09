from datetime import datetime
from enum import Enum
from typing import Any, Optional

from sqlalchemy.orm import Session, joinedload

from backend.models.busqueda import Busqueda, Oferta
from backend.models.enums import EstadoViaje
from backend.models.viaje import Viaje


def _opciones_viaje():
    return (
        joinedload(Viaje.oferta).joinedload(Oferta.plataforma),
        joinedload(Viaje.oferta).joinedload(Oferta.conductor),
        joinedload(Viaje.oferta).joinedload(Oferta.vehiculo),
        joinedload(Viaje.oferta).joinedload(Oferta.busqueda),
        joinedload(Viaje.comision),
    )


def obtener_viaje_por_id(db: Session, id_viaje: int) -> Optional[Viaje]:
    """Busca un viaje por su llave primaria (id_viaje) cargando oferta y relaciones."""
    return (
        db.query(Viaje)
        .options(*_opciones_viaje())
        .filter(Viaje.id_viaje == id_viaje)
        .first()
    )


def obtener_viaje_por_oferta(db: Session, id_oferta: int) -> Optional[Viaje]:
    """Verifica si una oferta ya tiene un viaje asociado (relación 1:1)."""
    return db.query(Viaje).filter(Viaje.id_oferta == id_oferta).first()


def listar_viajes_por_usuario(db: Session, id_usuario: int) -> list[Viaje]:
    """Consulta el historial de viajes de un pasajero navegando Viaje -> Oferta -> Busqueda (DSS06P)."""
    return (
        db.query(Viaje)
        .options(*_opciones_viaje())
        .join(Oferta, Viaje.id_oferta == Oferta.id_oferta)
        .join(Busqueda, Oferta.id_busqueda == Busqueda.id_busqueda)
        .filter(Busqueda.id_usuario == id_usuario)
        .order_by(Viaje.id_viaje.desc())
        .all()
    )


def listar_todos_los_viajes(
    db: Session, estado: Optional[EstadoViaje | str] = None
) -> list[Viaje]:
    """Lista todos los viajes del sistema ordenados del más reciente al más antiguo (Administrador)."""
    consulta = db.query(Viaje).options(*_opciones_viaje())
    if estado is not None:
        estado_valor = (
            estado.value if isinstance(estado, EstadoViaje) else estado.strip().upper()
        )
        consulta = consulta.filter(Viaje.estado == estado_valor)
    return consulta.order_by(Viaje.id_viaje.desc()).all()


def crear_viaje(
    db: Session,
    *,
    id_oferta: int,
    estado: EstadoViaje | str = EstadoViaje.SOLICITADO.value,
    fecha_hora_inicio: Optional[datetime] = None,
    commit: bool = True,
) -> Viaje:
    """Registra un nuevo viaje a partir de la oferta seleccionada (DSS05P)."""
    estado_valor = estado.value if isinstance(estado, EstadoViaje) else estado
    nuevo_viaje = Viaje(
        id_oferta=id_oferta,
        estado=estado_valor,
        fecha_hora_inicio=fecha_hora_inicio,
    )
    db.add(nuevo_viaje)
    if commit:
        db.commit()
        db.refresh(nuevo_viaje)
    else:
        db.flush()
    return nuevo_viaje


def actualizar_estado_viaje(
    db: Session,
    viaje_db: Viaje,
    campos: dict[str, Any],
    commit: bool = True,
) -> Viaje:
    """Actualiza el estado, fechas y precio final de un viaje existente."""
    for campo, valor in campos.items():
        if isinstance(valor, Enum):
            valor = valor.value
        setattr(viaje_db, campo, valor)

    if commit:
        db.commit()
        db.refresh(viaje_db)
    else:
        db.flush()
    return viaje_db


def persistir_viajes_actualizados(db: Session, viajes: list[Viaje]) -> None:
    """Confirma cambios pendientes sobre viajes modificados y los refresca."""
    if not viajes or db is None:
        return
    db.commit()
    for viaje in viajes:
        db.refresh(viaje)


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