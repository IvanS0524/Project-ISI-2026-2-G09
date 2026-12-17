"""Enumeraciones formales del dominio alineadas con database/schema.sql."""

from enum import Enum, IntEnum


class EstadoUsuario(str, Enum):
    ACTIVO = "ACTIVO"
    INACTIVO = "INACTIVO"
    SUSPENDIDO = "SUSPENDIDO"


class EstadoPlataforma(str, Enum):
    ACTIVO = "ACTIVO"
    INACTIVO = "INACTIVO"


class EstadoBusqueda(str, Enum):
    PENDIENTE = "PENDIENTE"
    PROCESANDO = "PROCESANDO"
    COMPLETADA = "COMPLETADA"
    SIN_RESULTADOS = "SIN_RESULTADOS"
    ERROR = "ERROR"


class EstadoOferta(str, Enum):
    DISPONIBLE = "DISPONIBLE"
    SELECCIONADA = "SELECCIONADA"
    NO_DISPONIBLE = "NO_DISPONIBLE"
    EXPIRADA = "EXPIRADA"


class EstadoViaje(str, Enum):
    SOLICITADO = "SOLICITADO"
    ACEPTADO = "ACEPTADO"
    EN_CURSO = "EN_CURSO"
    COMPLETADO = "COMPLETADO"
    CANCELADO = "CANCELADO"


class EstadoConfiguracion(str, Enum):
    ACTIVA = "ACTIVA"
    INACTIVA = "INACTIVA"


class EstadoComision(str, Enum):
    GENERADA = "GENERADA"
    PAGADA = "PAGADA"
    ANULADA = "ANULADA"


class RolId(IntEnum):
    PASAJERO = 1
    ADMINISTRADOR = 2


class PlataformaSoportada(str, Enum):
    UBER = "uber"
    DIDI = "didi"
    INDRIVE = "indrive"


class TipoVehiculo(str, Enum):
    CARRO = "CARRO"
    MOTO = "MOTO"


PLATAFORMAS_SOPORTADAS: tuple[str, ...] = tuple(
    plataforma.value for plataforma in PlataformaSoportada
)


__all__ = [
    "EstadoUsuario",
    "EstadoPlataforma",
    "EstadoBusqueda",
    "EstadoOferta",
    "EstadoViaje",
    "EstadoConfiguracion",
    "EstadoComision",
    "RolId",
    "PlataformaSoportada",
    "TipoVehiculo",
    "PLATAFORMAS_SOPORTADAS",
]