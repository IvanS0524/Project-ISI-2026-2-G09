from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.models.busqueda import (
    Busqueda,
    Conductor,
    Oferta,
    Plataforma,
    Vehiculo,
)
from backend.models.enums import (
    PLATAFORMAS_SOPORTADAS,
    EstadoBusqueda,
    EstadoOferta,
    EstadoPlataforma,
    TipoVehiculo,
)


def _opciones_busqueda():
    return (
        selectinload(Busqueda.ofertas).joinedload(Oferta.plataforma),
        selectinload(Busqueda.ofertas).joinedload(Oferta.conductor),
        selectinload(Busqueda.ofertas).joinedload(Oferta.vehiculo),
    )


def listar_plataformas_activas(db: Session) -> list[Plataforma]:
    """Obtiene las plataformas soportadas (Uber, DiDi, inDrive) con estado 'ACTIVO'."""
    return (
        db.query(Plataforma)
        .filter(
            Plataforma.estado == EstadoPlataforma.ACTIVO.value,
            func.lower(Plataforma.nombre).in_(PLATAFORMAS_SOPORTADAS),
        )
        .order_by(Plataforma.id_plataforma.asc())
        .all()
    )


def listar_conductores(db: Session) -> list[Conductor]:
    """Obtiene los conductores registrados en la base de datos."""
    return db.query(Conductor).order_by(Conductor.id_conductor.asc()).all()


def filtrar_vehiculos_por_tipo(
    vehiculos: list[Vehiculo], tipo_vehiculo: Optional[TipoVehiculo | str] = None
) -> list[Vehiculo]:
    """Filtra vehículos por tipo (MOTO/CARRO) con respaldo seguro si no hay coincidencias."""
    if tipo_vehiculo is None or not vehiculos:
        return vehiculos

    tipo_norm = (
        tipo_vehiculo.value
        if isinstance(tipo_vehiculo, TipoVehiculo)
        else str(tipo_vehiculo).strip().upper()
    )
    if tipo_norm == TipoVehiculo.MOTO.value:
        filtrados = [v for v in vehiculos if "moto" in str(getattr(v, "tipo", "") or "").lower()]
    elif tipo_norm == TipoVehiculo.CARRO.value:
        filtrados = [
            v for v in vehiculos if "moto" not in str(getattr(v, "tipo", "") or "").lower()
        ]
    else:
        filtrados = []

    return filtrados if filtrados else vehiculos


def listar_vehiculos(
    db: Session, tipo_vehiculo: Optional[TipoVehiculo | str] = None
) -> list[Vehiculo]:
    """Obtiene los vehículos registrados filtrando por tipo (MOTO/CARRO) con respaldo seguro."""
    vehiculos = db.query(Vehiculo).order_by(Vehiculo.id_vehiculo.asc()).all()
    return filtrar_vehiculos_por_tipo(vehiculos, tipo_vehiculo)


def crear_busqueda(
    db: Session,
    *,
    origen: str,
    destino: str,
    id_usuario: int,
    estado: EstadoBusqueda | str = EstadoBusqueda.PROCESANDO.value,
    commit: bool = True,
) -> Busqueda:
    """Registra una nueva solicitud de búsqueda unificada en PostgreSQL (DSS04P)."""
    estado_valor = estado.value if isinstance(estado, EstadoBusqueda) else estado
    nueva_busqueda = Busqueda(
        origen=origen,
        destino=destino,
        id_usuario=id_usuario,
        estado=estado_valor,
    )
    db.add(nueva_busqueda)
    if commit:
        db.commit()
        db.refresh(nueva_busqueda)
    else:
        db.flush()
    return nueva_busqueda


def actualizar_estado_busqueda(
    db: Session,
    busqueda_db: Busqueda,
    nuevo_estado: EstadoBusqueda | str,
    commit: bool = True,
) -> Busqueda:
    """Actualiza el estado de una búsqueda (ej. a 'COMPLETADA' o 'SIN_RESULTADOS')."""
    busqueda_db.estado = (
        nuevo_estado.value if isinstance(nuevo_estado, EstadoBusqueda) else nuevo_estado
    )
    if commit:
        db.commit()
        db.refresh(busqueda_db)
    else:
        db.flush()
    return busqueda_db


def crear_oferta(
    db: Session,
    id_busqueda: int,
    id_plataforma: int,
    id_conductor: int,
    id_vehiculo: int,
    precio_estimado: Decimal,
    tiempo_estimado: int,
    distancia: Decimal,
    estado: EstadoOferta | str = EstadoOferta.DISPONIBLE.value,
    commit: bool = True,
) -> Oferta:
    """Inserta una oferta de transporte asociada a una búsqueda en la tabla 'oferta'."""
    estado_valor = estado.value if isinstance(estado, EstadoOferta) else estado
    nueva_oferta = Oferta(
        id_busqueda=id_busqueda,
        id_plataforma=id_plataforma,
        id_conductor=id_conductor,
        id_vehiculo=id_vehiculo,
        precio_estimado=precio_estimado,
        tiempo_estimado=tiempo_estimado,
        distancia=distancia,
        estado=estado_valor,
    )
    db.add(nueva_oferta)
    if commit:
        db.commit()
        db.refresh(nueva_oferta)
    else:
        db.flush()
    return nueva_oferta


def obtener_busqueda_por_id(
    db: Session, id_busqueda: int
) -> Optional[Busqueda]:
    """Busca una solicitud de búsqueda por su ID cargando sus ofertas y relaciones."""
    return (
        db.query(Busqueda)
        .options(*_opciones_busqueda())
        .filter(Busqueda.id_busqueda == id_busqueda)
        .first()
    )


def obtener_oferta_por_id(db: Session, id_oferta: int) -> Optional[Oferta]:
    """Busca una oferta específica por su identificador único cargando sus relaciones."""
    return (
        db.query(Oferta)
        .options(
            joinedload(Oferta.plataforma),
            joinedload(Oferta.conductor),
            joinedload(Oferta.vehiculo),
            joinedload(Oferta.busqueda),
        )
        .filter(Oferta.id_oferta == id_oferta)
        .first()
    )


def actualizar_estado_oferta(
    db: Session,
    oferta_db: Oferta,
    nuevo_estado: EstadoOferta | str,
    commit: bool = True,
) -> Oferta:
    """Actualiza el estado de una oferta (ej. 'SELECCIONADA', 'EXPIRADA')."""
    oferta_db.estado = (
        nuevo_estado.value if isinstance(nuevo_estado, EstadoOferta) else nuevo_estado
    )
    if commit:
        db.commit()
        db.refresh(oferta_db)
    else:
        db.flush()
    return oferta_db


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