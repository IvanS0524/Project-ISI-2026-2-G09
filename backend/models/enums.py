"""Enumeraciones formales del dominio alineadas con database/schema.sql."""

from enum import Enum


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


__all__ = [
    "EstadoUsuario",
    "EstadoPlataforma",
    "EstadoBusqueda",
    "EstadoOferta",
    "EstadoViaje",
    "EstadoConfiguracion",
    "EstadoComision",
]