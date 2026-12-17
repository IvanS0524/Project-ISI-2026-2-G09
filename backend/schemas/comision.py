from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, computed_field

from backend.models.enums import EstadoComision, EstadoConfiguracion
from backend.schemas.viaje import ViajeRespuesta


class ConfiguracionComisionCrear(BaseModel):
    """Esquema de entrada para que un administrador cree una regla de comisión."""

    porcentaje: Decimal = Field(
        ..., ge=0, le=100, max_digits=5, decimal_places=2, examples=[Decimal("5.50")]
    )
    fecha_inicio: datetime = Field(
        ..., examples=["2026-10-01T00:00:00"]
    )
    fecha_fin: Optional[datetime] = Field(None)
    estado: EstadoConfiguracion = Field(default=EstadoConfiguracion.ACTIVA)
    id_administrador: Optional[int] = Field(default=None, gt=0, examples=[5])


class ConfiguracionComisionRespuesta(BaseModel):
    """Esquema de salida para una configuración de comisión."""

    id_configuracion: int
    porcentaje: Decimal
    fecha_inicio: datetime
    fecha_fin: Optional[datetime] = None
    estado: EstadoConfiguracion
    id_administrador: int

    model_config = ConfigDict(from_attributes=True)


class ComisionRespuesta(BaseModel):
    """Esquema de salida para la comisión de un viaje con cálculo dinámico del monto."""

    id_comision: int
    porcentaje_aplicado: Decimal
    fecha_generacion: datetime
    estado: EstadoComision
    id_viaje: int
    id_configuracion: int
    viaje: Optional[ViajeRespuesta] = None
    configuracion: Optional[ConfiguracionComisionRespuesta] = None

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def monto_calculado(self) -> Decimal:
        """Calcula el valor monetario de la comisión al serializar la respuesta."""
        if (
            self.estado == EstadoComision.ANULADA
            or self.viaje is None
            or self.viaje.precio_final is None
        ):
            return Decimal("0.00")
        return round(
            (self.viaje.precio_final * self.porcentaje_aplicado) / Decimal("100"),
            2,
        )