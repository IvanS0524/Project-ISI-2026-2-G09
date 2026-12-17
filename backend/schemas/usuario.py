from datetime import date, datetime
import re
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.models.enums import EstadoUsuario, RolId

_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_CONTRASENA_BYTES = 72


def _validar_correo(valor: str) -> str:
    """Valida formato básico de correo electrónico y normaliza espacios."""
    limpio = str(valor).strip()
    if not _EMAIL_REGEX.match(limpio):
        raise ValueError("El formato del correo electrónico no es válido.")
    return limpio


def _validar_contrasena_bcrypt(valor: str) -> str:
    """Rechaza contraseñas cuya codificación UTF-8 exceda el límite de 72 bytes de bcrypt."""
    if len(valor.encode("utf-8")) > MAX_CONTRASENA_BYTES:
        raise ValueError(
            "La contraseña no puede superar los 72 bytes en formato UTF-8."
        )
    return valor


class RolRespuesta(BaseModel):
    """Esquema de salida para la entidad Rol."""

    id_rol: int
    nombre: str

    model_config = ConfigDict(from_attributes=True)


class UsuarioBase(BaseModel):
    """Atributos comunes compartidos por los esquemas de Usuario."""

    nombre: str = Field(
        ..., min_length=2, max_length=100, examples=["Carlos Mendoza"]
    )
    correo: str = Field(
        ..., max_length=150, examples=["carlos.mendoza@unicartagena.edu.co"]
    )
    telefono: Optional[str] = Field(
        None, max_length=20, examples=["3001234567"]
    )
    fecha_nacimiento: Optional[date] = Field(None, examples=["2003-05-14"])

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, v: str) -> str:
        return _validar_correo(v)


class UsuarioCrear(UsuarioBase):
    """Esquema de entrada para registrar un nuevo usuario pasajero (DSS01P)."""

    contrasena: str = Field(..., min_length=6, max_length=MAX_CONTRASENA_BYTES)

    @field_validator("contrasena")
    @classmethod
    def validar_contrasena_bytes(cls, v: str) -> str:
        return _validar_contrasena_bcrypt(v)


class UsuarioLogin(BaseModel):
    """Esquema de entrada para iniciar sesión (DSS02P)."""

    correo: str = Field(
        ..., examples=["carlos.mendoza@unicartagena.edu.co"]
    )
    contrasena: str = Field(..., examples=["Pasajero123*"])

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, v: str) -> str:
        return _validar_correo(v)


class UsuarioActualizar(BaseModel):
    """Esquema de entrada para actualizar el perfil del usuario (DSS03P)."""

    nombre: Optional[str] = Field(None, min_length=2, max_length=100)
    telefono: Optional[str] = Field(None, max_length=20)
    fecha_nacimiento: Optional[date] = None


class UsuarioEstadoActualizar(BaseModel):
    """Esquema de entrada para cambiar el estado de una cuenta de usuario (Administrador)."""

    estado: EstadoUsuario = Field(
        ..., examples=[EstadoUsuario.ACTIVO.value]
    )


class GoogleAuthSolicitud(BaseModel):
    """Esquema de entrada para autenticar o registrar un usuario con Google OAuth 2.0."""

    id_token: str = Field(..., min_length=20)


class RecuperacionSolicitar(BaseModel):
    """Esquema de entrada para solicitar un código de recuperación por correo."""

    correo: str = Field(..., min_length=5, max_length=150)

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, v: str) -> str:
        return _validar_correo(v)


class RecuperacionConfirmar(BaseModel):
    """Esquema de entrada para confirmar el código de recuperación y actualizar la contraseña."""

    correo: str = Field(..., min_length=5, max_length=150)
    codigo: str = Field(..., min_length=6, max_length=6)
    nueva_contrasena: str = Field(..., min_length=6, max_length=MAX_CONTRASENA_BYTES)

    @field_validator("correo")
    @classmethod
    def validar_correo(cls, v: str) -> str:
        return _validar_correo(v)

    @field_validator("nueva_contrasena")
    @classmethod
    def validar_nueva_contrasena_bytes(cls, v: str) -> str:
        return _validar_contrasena_bcrypt(v)


class UsuarioRespuesta(UsuarioBase):
    """Esquema de salida con los datos públicos del usuario (sin contraseña)."""

    id_usuario: int
    fecha_registro: datetime
    estado: EstadoUsuario
    id_rol: int
    rol: Optional[RolRespuesta] = None

    model_config = ConfigDict(from_attributes=True)


class AuthRespuesta(UsuarioRespuesta):
    """Esquema de salida autenticado que preserva los campos del usuario e incluye JWT."""

    access_token: str
    token_type: str = "bearer"