from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.models.enums import (
    EstadoBusqueda,
    EstadoOferta,
    EstadoPlataforma,
    TipoVehiculo,
)


class PlataformaRespuesta(BaseModel):
    """Esquema de salida para la entidad Plataforma."""

    id_plataforma: int
    nombre: str
    estado: EstadoPlataforma

    model_config = ConfigDict(from_attributes=True)


class ConductorRespuesta(BaseModel):
    """Esquema de salida para la entidad Conductor."""

    id_conductor: int
    nombre: str
    calificacion: Optional[Decimal] = None
    telefono: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class VehiculoRespuesta(BaseModel):
    """Esquema de salida para la entidad Vehiculo."""

    id_vehiculo: int
    placa: str
    marca: str
    modelo: str
    tipo: str

    model_config = ConfigDict(from_attributes=True)


class BusquedaResumenRespuesta(BaseModel):
    """Esquema resumen de la búsqueda asociada a una oferta (origen, destino y pasajero)."""

    id_busqueda: int
    origen: str
    destino: str
    fecha_hora: datetime
    id_usuario: int

    model_config = ConfigDict(from_attributes=True)


class OfertaRespuesta(BaseModel):
    """Esquema de salida para una oferta de transporte con sus detalles anidados."""

    id_oferta: int
    precio_estimado: Decimal
    tiempo_estimado: int
    eta_llegada: Optional[int] = None
    distancia: Decimal
    fecha_hora_respuesta: datetime
    estado: EstadoOferta
    id_busqueda: int
    plataforma: PlataformaRespuesta
    conductor: ConductorRespuesta
    vehiculo: VehiculoRespuesta
    busqueda: Optional[BusquedaResumenRespuesta] = None

    model_config = ConfigDict(from_attributes=True)


class BusquedaCrear(BaseModel):
    """Esquema de entrada para solicitar una búsqueda unificada (DSS04P)."""

    origen: str = Field(
        ...,
        min_length=3,
        max_length=255,
        examples=["Universidad de Cartagena - Campus Piedra de Bolívar"],
    )
    destino: str = Field(
        ...,
        min_length=3,
        max_length=255,
        examples=["Centro Histórico - Torre del Reloj"],
    )
    id_usuario: Optional[int] = Field(default=None, gt=0, examples=[1])
    tipo_vehiculo: TipoVehiculo = Field(
        default=TipoVehiculo.CARRO,
        examples=["CARRO", "MOTO"],
    )
    origen_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    origen_lon: Optional[float] = Field(default=None, ge=-180, le=180)
    destino_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    destino_lon: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("tipo_vehiculo", mode="before")
    @classmethod
    def normalizar_tipo_vehiculo(cls, valor: object) -> object:
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return TipoVehiculo.CARRO
        if isinstance(valor, str):
            return valor.strip().upper()
        return valor


class BusquedaRespuesta(BaseModel):
    """Esquema de salida de una búsqueda unificada con sus ofertas asociadas."""

    id_busqueda: int
    origen: str
    destino: str
    fecha_hora: datetime
    estado: EstadoBusqueda
    id_usuario: int
    ofertas: list[OfertaRespuesta] = []

    model_config = ConfigDict(from_attributes=True)