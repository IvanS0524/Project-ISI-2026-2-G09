from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.models.enums import EstadoViaje
from backend.schemas.busqueda import OfertaRespuesta


class ViajeCrear(BaseModel):
    """Esquema de entrada para registrar un viaje al seleccionar una oferta (DSS05P)."""

    id_oferta: int = Field(
        ...,
        gt=0,
        description="Identificador único de la oferta seleccionada por el pasajero",
        examples=[3],
    )


class ViajeActualizarEstado(BaseModel):
    """Esquema de entrada para actualizar el estado y datos de cierre de un viaje."""

    estado: EstadoViaje = Field(..., examples=[EstadoViaje.COMPLETADO.value])
    precio_final: Optional[Decimal] = Field(
        None, ge=0, max_digits=10, decimal_places=2, examples=[Decimal("15500.00")]
    )
    fecha_hora_inicio: Optional[datetime] = None
    fecha_hora_fin: Optional[datetime] = None


class ViajeRespuesta(BaseModel):
    """Esquema de salida con el detalle del viaje y la oferta seleccionada (DSS06P)."""

    id_viaje: int
    fecha_hora_inicio: Optional[datetime] = None
    fecha_hora_fin: Optional[datetime] = None
    precio_final: Optional[Decimal] = None
    estado: EstadoViaje
    id_oferta: int
    oferta: Optional[OfertaRespuesta] = None

    model_config = ConfigDict(from_attributes=True)