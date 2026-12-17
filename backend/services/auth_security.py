import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import ExpiredSignatureError, InvalidTokenError
from sqlalchemy.orm import Session

from backend.database.conexion import get_db
from backend.database.repository import usuario_repository
from backend.models.enums import EstadoUsuario, RolId
from backend.models.usuario import Usuario

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

logger = logging.getLogger(__name__)

JWT_ALGORITHM = "HS256"
DEFAULT_JWT_EXPIRE_MINUTES = 1440

_DEV_FALLBACK_SECRET = secrets.token_hex(32)
_WARNED_DEV_SECRET = False
_PLACEHOLDER_SECRETS = {
    "changeme",
    "change-me",
    "tu_jwt_secret_aqui",
    "secret",
    "jwt_secret",
    "replace_me",
}

_bearer_scheme = HTTPBearer(auto_error=False)


def _es_entorno_produccion() -> bool:
    entorno = (os.getenv("APP_ENV") or os.getenv("ENVIRONMENT") or "").strip().lower()
    return entorno in {"production", "prod"}


def _obtener_jwt_secret() -> str:
    """Obtiene la llave de firma JWT desde entorno, exigiendo configuración explícita en producción."""
    global _WARNED_DEV_SECRET
    secreto = (os.getenv("JWT_SECRET_KEY") or "").strip()
    es_placeholder = not secreto or secreto.lower() in _PLACEHOLDER_SECRETS or len(secreto) < 16

    if not es_placeholder:
        return secreto

    if _es_entorno_produccion():
        raise RuntimeError("JWT_SECRET_KEY debe configurarse en producción.")

    if not _WARNED_DEV_SECRET:
        logger.warning(
            "JWT_SECRET_KEY no configurada o insegura; usando llave efímera solo para desarrollo/pruebas."
        )
        _WARNED_DEV_SECRET = True
    return _DEV_FALLBACK_SECRET


def _obtener_jwt_expire_minutes() -> int:
    crudo = (os.getenv("JWT_EXPIRE_MINUTES") or "").strip()
    if not crudo:
        return DEFAULT_JWT_EXPIRE_MINUTES
    try:
        minutos = int(crudo)
        return minutos if minutos > 0 else DEFAULT_JWT_EXPIRE_MINUTES
    except ValueError:
        return DEFAULT_JWT_EXPIRE_MINUTES


def crear_access_token(usuario: Usuario) -> str:
    """Genera un JWT HS256 con la identidad mínima y rol del usuario."""
    ahora = datetime.now(timezone.utc)
    expira = ahora + timedelta(minutes=_obtener_jwt_expire_minutes())
    payload = {
        "sub": str(usuario.id_usuario),
        "id_rol": int(usuario.id_rol),
        "correo": str(usuario.correo),
        "iat": int(ahora.timestamp()),
        "exp": int(expira.timestamp()),
    }
    return jwt.encode(payload, _obtener_jwt_secret(), algorithm=JWT_ALGORITHM)


def decodificar_access_token(token: str) -> dict[str, Any]:
    """Verifica firma HS256, expiración y claims mínimos de un token JWT."""
    try:
        payload = jwt.decode(
            token,
            _obtener_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
    except ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de sesión ha expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticación inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not isinstance(payload, dict) or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticación inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Usuario:
    """Dependencia FastAPI que valida Bearer JWT y verifica que el usuario exista y esté ACTIVO."""
    if not credentials or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Se requiere autenticación mediante token Bearer.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decodificar_access_token(credentials.credentials)
    try:
        id_usuario = int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticación inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    usuario = usuario_repository.obtener_por_id(db, id_usuario)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión ya no es válida.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if usuario.estado != EstadoUsuario.ACTIVO:
        estado_actual = (
            usuario.estado.value
            if isinstance(usuario.estado, EstadoUsuario)
            else usuario.estado
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"La cuenta del usuario se encuentra en estado {estado_actual}.",
        )

    return usuario


def require_admin(current_user: Usuario = Depends(get_current_user)) -> Usuario:
    """Dependencia FastAPI que exige rol ADMINISTRADOR."""
    if int(current_user.id_rol) != int(RolId.ADMINISTRADOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador para realizar esta acción.",
        )
    return current_user


def verificar_propietario_o_admin(
    current_user: Usuario, id_usuario_objetivo: int
) -> None:
    """Permite acceso al dueño del recurso o a un administrador; rechaza otros casos con 403."""
    if int(current_user.id_rol) == int(RolId.ADMINISTRADOR):
        return
    if int(current_user.id_usuario) != int(id_usuario_objetivo):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para acceder o modificar recursos de otro usuario.",
        )
