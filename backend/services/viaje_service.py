from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.database.repository import (
    busqueda_repository,
    comision_repository,
    usuario_repository,
    viaje_repository,
)
from backend.models.enums import EstadoComision, EstadoOferta, EstadoViaje
from backend.models.viaje import Viaje
from backend.schemas.viaje import ViajeActualizarEstado, ViajeCrear

TIMEOUT_VIAJE_SOLICITADO_MIN = 5
TARIFA_NO_SHOW = Decimal("3000.00")
ESTADOS_TERMINALES_VIAJE = frozenset(
    {EstadoViaje.COMPLETADO, EstadoViaje.CANCELADO}
)

# Máquina de estados del viaje: estado actual -> estados destino permitidos.
TRANSICIONES_VIAJE: dict[EstadoViaje, set[EstadoViaje]] = {
    EstadoViaje.SOLICITADO: {
        EstadoViaje.ACEPTADO,
        EstadoViaje.EN_CURSO,
        EstadoViaje.COMPLETADO,
        EstadoViaje.CANCELADO,
    },
    EstadoViaje.ACEPTADO: {
        EstadoViaje.EN_CURSO,
        EstadoViaje.COMPLETADO,
        EstadoViaje.CANCELADO,
    },
    EstadoViaje.EN_CURSO: {EstadoViaje.COMPLETADO, EstadoViaje.CANCELADO},
    EstadoViaje.COMPLETADO: set(),
    EstadoViaje.CANCELADO: set(),
}


def _ahora_utc_naive() -> datetime:
    """Devuelve la fecha/hora actual en UTC sin tzinfo para columnas TIMESTAMP."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalizar_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Convierte datetimes con zona horaria a UTC naive."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _verificar_propiedad_viaje(
    viaje: Viaje, id_usuario_solicitante: Optional[int], es_admin: bool
) -> None:
    """Valida que un pasajero solo consulte o modifique sus propios viajes."""
    if id_usuario_solicitante is None or es_admin:
        return
    oferta = getattr(viaje, "oferta", None)
    busqueda = getattr(oferta, "busqueda", None) if oferta is not None else None
    id_dueno = getattr(busqueda, "id_usuario", None) if busqueda is not None else None
    if id_dueno is None or int(id_dueno) != int(id_usuario_solicitante):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para acceder o modificar viajes de otro usuario.",
        )


def solicitar_viaje(
    db: Session,
    datos: ViajeCrear,
    id_usuario_solicitante: Optional[int] = None,
    es_admin: bool = False,
) -> Viaje:
    """
    Caso de Uso DSS05P: Selecciona una oferta de transporte y registra el viaje
    en estado 'SOLICITADO' dentro de una transacción atómica.
    """
    oferta = busqueda_repository.obtener_oferta_por_id(db, datos.id_oferta)
    if not oferta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"La oferta con id {datos.id_oferta} no existe.",
        )

    if id_usuario_solicitante is not None and not es_admin:
        busqueda = getattr(oferta, "busqueda", None)
        id_dueno = getattr(busqueda, "id_usuario", None) if busqueda is not None else None
        if id_dueno is None or int(id_dueno) != int(id_usuario_solicitante):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puedes solicitar un viaje sobre una oferta de otro usuario.",
            )

    if oferta.estado in (EstadoOferta.NO_DISPONIBLE, EstadoOferta.EXPIRADA):
        estado_oferta = (
            oferta.estado.value
            if isinstance(oferta.estado, EstadoOferta)
            else oferta.estado
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La oferta seleccionada no está disponible (estado actual: {estado_oferta}).",
        )

    viaje_existente = viaje_repository.obtener_viaje_por_oferta(
        db, datos.id_oferta
    )
    if viaje_existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Esta oferta ya fue seleccionada previamente para un viaje.",
        )

    try:
        viaje = viaje_repository.crear_viaje(
            db=db,
            id_oferta=datos.id_oferta,
            estado=EstadoViaje.SOLICITADO,
            fecha_hora_inicio=_ahora_utc_naive(),
            commit=False,
        )
        busqueda_repository.actualizar_estado_oferta(
            db, oferta, EstadoOferta.SELECCIONADA, commit=False
        )
        viaje_repository.confirmar_transaccion(db, viaje)
        return viaje
    except Exception:
        viaje_repository.revertir_transaccion(db)
        raise


def obtener_viaje(
    db: Session,
    id_viaje: int,
    id_usuario_solicitante: Optional[int] = None,
    es_admin: bool = False,
) -> Viaje:
    """Obtiene el detalle de un viaje por su ID verificando propiedad cuando aplica."""
    viaje = viaje_repository.obtener_viaje_por_id(db, id_viaje)
    if not viaje:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"El viaje con id {id_viaje} no existe.",
        )
    _verificar_propiedad_viaje(viaje, id_usuario_solicitante, es_admin)
    return viaje


def limpiar_viajes_solicitados_huerfanos(
    db: Session,
    viajes: list[Viaje],
    minutos_limite: int = TIMEOUT_VIAJE_SOLICITADO_MIN,
) -> list[Viaje]:
    """
    Marca automáticamente como CANCELADO (precio_final = 0.00) cualquier viaje
    huérfano en estado SOLICITADO con más de `minutos_limite` minutos desde inicio.
    """
    limite = timedelta(minutes=minutos_limite)
    actualizados: list[Viaje] = []
    ahora_utc = _ahora_utc_naive()

    for viaje in viajes:
        if viaje.estado != EstadoViaje.SOLICITADO or viaje.fecha_hora_inicio is None:
            continue
        inicio_utc = _normalizar_utc_naive(viaje.fecha_hora_inicio)
        if inicio_utc is None:
            continue
        if (ahora_utc - inicio_utc) > limite:
            viaje.estado = EstadoViaje.CANCELADO.value
            viaje.precio_final = Decimal("0.00")
            viaje.fecha_hora_fin = ahora_utc if ahora_utc >= inicio_utc else inicio_utc
            actualizados.append(viaje)

    if actualizados:
        viaje_repository.persistir_viajes_actualizados(db, actualizados)

    return viajes


def consultar_historial_usuario(db: Session, id_usuario: int) -> list[Viaje]:
    """Caso de Uso DSS06P: Lista el historial de viajes realizados por un pasajero."""
    usuario = usuario_repository.obtener_por_id(db, id_usuario)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario consultado no existe.",
        )
    viajes = viaje_repository.listar_viajes_por_usuario(db, id_usuario)
    return limpiar_viajes_solicitados_huerfanos(db, viajes)


def listar_viajes_sistema(
    db: Session, estado: Optional[EstadoViaje | str] = None
) -> list[Viaje]:
    """Caso de Uso Administrador: Lista todos los viajes registrados en el sistema."""
    return viaje_repository.listar_todos_los_viajes(db, estado=estado)


def actualizar_estado_viaje(
    db: Session,
    id_viaje: int,
    datos: ViajeActualizarEstado,
    id_usuario_solicitante: Optional[int] = None,
    es_admin: bool = False,
) -> Viaje:
    """
    Actualiza el estado de un viaje (SOLICITADO -> ACEPTADO -> EN_CURSO -> COMPLETADO / CANCELADO).
    Rechaza mutaciones sobre estados terminales, normaliza fechas a UTC y genera la comisión
    de forma atómica cuando pasa a COMPLETADO.
    """
    viaje = obtener_viaje(db, id_viaje)
    _verificar_propiedad_viaje(viaje, id_usuario_solicitante, es_admin)

    estado_actual = (
        viaje.estado.value
        if isinstance(viaje.estado, EstadoViaje)
        else viaje.estado
    )
    estado_nuevo = (
        datos.estado.value
        if isinstance(datos.estado, EstadoViaje)
        else datos.estado
    )

    if viaje.estado in ESTADOS_TERMINALES_VIAJE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El viaje ya se encuentra en estado terminal ({estado_actual}) y no puede modificarse.",
        )

    if datos.estado != viaje.estado and datos.estado not in TRANSICIONES_VIAJE.get(viaje.estado, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Transición de estado no permitida: {estado_actual} -> {estado_nuevo}.",
        )

    campos = datos.model_dump(exclude_unset=True)
    # Liquidación controlada exclusivamente por el servidor (se ignora monto arbitrario del cliente)
    campos.pop("precio_final", None)
    campos.pop("es_no_show", None)
    fecha_inicio_in = _normalizar_utc_naive(datos.fecha_hora_inicio)
    fecha_fin_in = _normalizar_utc_naive(datos.fecha_hora_fin)
    fecha_inicio_db = _normalizar_utc_naive(viaje.fecha_hora_inicio)

    if "fecha_hora_inicio" in campos:
        campos["fecha_hora_inicio"] = fecha_inicio_in
    if "fecha_hora_fin" in campos:
        campos["fecha_hora_fin"] = fecha_fin_in

    fecha_inicio_ef = (
        fecha_inicio_in if "fecha_hora_inicio" in campos else fecha_inicio_db
    )
    if (
        fecha_fin_in is not None
        and fecha_inicio_ef is not None
        and fecha_fin_in < fecha_inicio_ef
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La fecha de fin no puede ser anterior a la fecha de inicio del viaje.",
        )

    if datos.estado == EstadoViaje.COMPLETADO:
        if campos.get("fecha_hora_fin") is None:
            ahora_utc = _ahora_utc_naive()
            campos["fecha_hora_fin"] = (
                ahora_utc
                if fecha_inicio_ef is None or ahora_utc >= fecha_inicio_ef
                else fecha_inicio_ef
            )
        campos["precio_final"] = (
            viaje.oferta.precio_estimado
            if (viaje.oferta is not None and viaje.oferta.precio_estimado is not None)
            else Decimal("0.00")
        )

    elif datos.estado == EstadoViaje.CANCELADO:
        if campos.get("fecha_hora_fin") is None:
            ahora_utc = _ahora_utc_naive()
            campos["fecha_hora_fin"] = (
                ahora_utc
                if fecha_inicio_ef is None or ahora_utc >= fecha_inicio_ef
                else fecha_inicio_ef
            )
        campos["precio_final"] = TARIFA_NO_SHOW if datos.es_no_show else Decimal("0.00")

    try:
        viaje_actualizado = viaje_repository.actualizar_estado_viaje(
            db, viaje, campos, commit=False
        )

        # Si el viaje se completó y aún no tiene comisión registrada, generarla en la misma transacción
        if viaje_actualizado.estado == EstadoViaje.COMPLETADO:
            comision_existente = comision_repository.obtener_comision_por_viaje(
                db, viaje_actualizado.id_viaje
            )
            config_activa = comision_repository.obtener_configuracion_activa(db)
            if not comision_existente and config_activa:
                comision_repository.crear_comision_viaje(
                    db=db,
                    id_viaje=viaje_actualizado.id_viaje,
                    id_configuracion=config_activa.id_configuracion,
                    porcentaje_aplicado=config_activa.porcentaje,
                    estado=EstadoComision.GENERADA,
                    commit=False,
                )

        viaje_repository.confirmar_transaccion(db, viaje_actualizado)
        if db is not None and viaje_actualizado.estado == EstadoViaje.COMPLETADO:
            return (
                viaje_repository.obtener_viaje_por_id(db, viaje_actualizado.id_viaje)
                or viaje_actualizado
            )
        return viaje_actualizado
    except Exception:
        viaje_repository.revertir_transaccion(db)
        raise