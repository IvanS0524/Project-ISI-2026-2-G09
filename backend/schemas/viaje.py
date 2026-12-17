from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.models.enums import EstadoComision, EstadoViaje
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
    es_no_show: bool = Field(
        default=False,
        description="Indica cancelación por inasistencia del pasajero (No-Show).",
    )
    precio_final: Optional[Decimal] = Field(
        None, ge=0, max_digits=10, decimal_places=2, examples=[Decimal("15500.00")]
    )
    fecha_hora_inicio: Optional[datetime] = None
    fecha_hora_fin: Optional[datetime] = None


class ViajeRespuesta(BaseModel):
    """Esquema de salida con el detalle del viaje, oferta y comisión histórica (DSS06P)."""

    id_viaje: int
    fecha_hora_inicio: Optional[datetime] = None
    fecha_hora_fin: Optional[datetime] = None
    precio_final: Optional[Decimal] = None
    estado: EstadoViaje
    id_oferta: int
    oferta: Optional[OfertaRespuesta] = None
    comision_porcentaje: Optional[Decimal] = None
    comision_monto: Optional[Decimal] = Decimal("0.00")
    comision_estado: Optional[EstadoComision] = None

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="after")
    def _normalizar_comision_historica(self) -> "ViajeRespuesta":
        if self.comision_estado == EstadoComision.ANULADA or self.comision_monto is None:
            self.comision_monto = Decimal("0.00")
        return self