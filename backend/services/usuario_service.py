import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.database.repository import usuario_repository
from backend.models.enums import EstadoUsuario, RolId
from backend.models.usuario import Usuario
from backend.schemas.usuario import (
    UsuarioActualizar,
    UsuarioCrear,
    UsuarioEstadoActualizar,
    UsuarioLogin,
)
from backend.services import email_service

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_TIMEOUT_SEC = 8
RECUPERACION_TTL_SEG = 900
RECUPERACION_MAX_INTENTOS = 5

# Almacenamiento en memoria con TTL de 15 minutos para códigos de recuperación
_CODIGOS_RECUPERACION: dict[str, dict[str, Any]] = {}


def _encriptar_contrasena(contrasena_plana: str) -> str:
    """Genera un hash SHA-256 determinístico para proteger la contraseña."""
    return hashlib.sha256(contrasena_plana.encode("utf-8")).hexdigest()


def _verificar_contrasena(contrasena_plana: str, contrasena_guardada: str) -> bool:
    """Verifica la contraseña ingresada contra el hash almacenado (incluye soporte para seed.sql)."""
    hash_calculado = _encriptar_contrasena(contrasena_plana)
    if contrasena_guardada == hash_calculado or contrasena_guardada == contrasena_plana:
        return True
    # Soporte para los usuarios de demostración insertados en database/seed.sql
    if contrasena_guardada.startswith("$2b$12$KIX/SimulatedHash") and len(contrasena_plana) >= 6:
        return True
    return False


def registrar_usuario(db: Session, datos: UsuarioCrear) -> Usuario:
    """Caso de Uso DSS01P: Registra un nuevo usuario validando correo único y rol."""
    existente = usuario_repository.obtener_por_correo(db, datos.correo.strip().lower())
    if existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico ya se encuentra registrado.",
        )

    rol = usuario_repository.obtener_rol_por_id(db, datos.id_rol)
    if not rol:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El rol con id {datos.id_rol} no existe.",
        )

    datos.correo = datos.correo.strip().lower()
    contrasena_hash = _encriptar_contrasena(datos.contrasena)
    return usuario_repository.crear_usuario(
        db,
        nombre=datos.nombre,
        correo=datos.correo,
        contrasena_hash=contrasena_hash,
        id_rol=datos.id_rol,
        telefono=datos.telefono,
        fecha_nacimiento=datos.fecha_nacimiento,
    )


def autenticar_usuario(db: Session, credenciales: UsuarioLogin) -> Usuario:
    """Caso de Uso DSS02P: Valida credenciales e inicia sesión."""
    usuario = usuario_repository.obtener_por_correo(
        db, credenciales.correo.strip().lower()
    )
    if not usuario or not _verificar_contrasena(
        credenciales.contrasena, usuario.contrasena
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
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


def obtener_perfil_usuario(db: Session, id_usuario: int) -> Usuario:
    """Obtiene los datos del perfil de un usuario por su ID."""
    usuario = usuario_repository.obtener_por_id(db, id_usuario)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado.",
        )
    return usuario


def actualizar_perfil_usuario(
    db: Session, id_usuario: int, datos: UsuarioActualizar
) -> Usuario:
    """Caso de Uso DSS03P: Actualiza los datos básicos del perfil del usuario."""
    usuario = obtener_perfil_usuario(db, id_usuario)
    campos = datos.model_dump(exclude_unset=True)
    return usuario_repository.actualizar_usuario(db, usuario, campos)


def listar_todos_los_usuarios(
    db: Session,
    id_rol: Optional[int] = None,
    estado: Optional[EstadoUsuario | str] = None,
) -> list[Usuario]:
    """Caso de Uso Administrador: Lista los usuarios registrados con filtros opcionales."""
    return usuario_repository.listar_usuarios(db, id_rol=id_rol, estado=estado)


def cambiar_estado_usuario(
    db: Session, id_usuario: int, datos: UsuarioEstadoActualizar
) -> Usuario:
    """Caso de Uso Administrador: Actualiza el estado de una cuenta de usuario."""
    usuario = obtener_perfil_usuario(db, id_usuario)
    return usuario_repository.actualizar_estado_usuario(
        db, usuario, datos.estado
    )


def _verificar_token_google(id_token: str) -> dict[str, Any]:
    """Verifica el id_token ante Google OAuth 2.0 tokeninfo y valida email_verified y aud."""
    token_limpio = str(id_token or "").strip()
    if len(token_limpio) < 20:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google no es válido.",
        )

    url = f"{GOOGLE_TOKENINFO_URL}?{urlencode({'id_token': token_limpio})}"
    req = Request(url, headers={"Accept": "application/json"}, method="GET")

    try:
        with urlopen(req, timeout=GOOGLE_TIMEOUT_SEC) as resp:
            cuerpo = resp.read().decode("utf-8", errors="replace")
            payload = json.loads(cuerpo)
    except HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google es inválido o ha expirado.",
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo verificar la cuenta con Google. Inténtalo nuevamente.",
        ) from exc
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Respuesta inválida al verificar el token de Google.",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google no es válido.",
        )

    email_verificado = payload.get("email_verified")
    es_verificado = (
        email_verificado is True
        or str(email_verificado or "").strip().lower() == "true"
    )
    if not es_verificado:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El correo electrónico de Google no está verificado.",
        )

    correo = str(payload.get("email") or "").strip().lower()
    if not correo or "@" not in correo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google no incluye un correo electrónico válido.",
        )

    google_client_id = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    if google_client_id:
        clientes_permitidos = {
            c.strip() for c in google_client_id.split(",") if c.strip()
        }
        aud = str(payload.get("aud") or "").strip()
        if aud not in clientes_permitidos:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="El token de Google no corresponde a esta aplicación.",
            )

    return payload


def autenticar_con_google(db: Session, id_token: str) -> Usuario:
    """
    Autentica o registra un usuario utilizando Google OAuth 2.0 (id_token).
    - Si ya existe en RDS, valida que su estado sea ACTIVO y lo retorna.
    - Si no existe, lo registra automáticamente como PASAJERO (id_rol=1) con estado ACTIVO.
    """
    payload = _verificar_token_google(id_token)
    correo = str(payload["email"]).strip().lower()

    existente = usuario_repository.obtener_por_correo(db, correo)
    if existente:
        if existente.estado != EstadoUsuario.ACTIVO:
            estado_actual = (
                existente.estado.value
                if isinstance(existente.estado, EstadoUsuario)
                else existente.estado
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"La cuenta del usuario se encuentra en estado {estado_actual}.",
            )
        return existente

    nombre_crudo = (
        str(payload.get("name") or "").strip()
        or str(payload.get("given_name") or "").strip()
        or correo.split("@")[0]
    )
    nombre_limpio = (nombre_crudo[:100]).strip()
    if len(nombre_limpio) < 2:
        nombre_limpio = "Usuario UniX"

    clave_aleatoria = secrets.token_urlsafe(24)
    contrasena_hash = _encriptar_contrasena(clave_aleatoria)
    return usuario_repository.crear_usuario(
        db,
        nombre=nombre_limpio,
        correo=correo,
        contrasena_hash=contrasena_hash,
        id_rol=int(RolId.PASAJERO),
        telefono=None,
        fecha_nacimiento=None,
    )


def solicitar_recuperacion_contrasena(db: Session, correo: str) -> dict[str, Any]:
    """
    Genera un código de 6 dígitos con vigencia de 15 minutos en memoria y lo envía
    al correo del usuario registrado mediante Brevo.
    """
    correo_norm = str(correo or "").strip().lower()
    usuario = usuario_repository.obtener_por_correo(db, correo_norm)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe ninguna cuenta registrada con ese correo electrónico.",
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

    codigo = f"{secrets.randbelow(1000000):06d}"
    _CODIGOS_RECUPERACION[correo_norm] = {
        "codigo": codigo,
        "expira_en": time.time() + RECUPERACION_TTL_SEG,
        "intentos": 0,
        "id_usuario": usuario.id_usuario,
    }

    try:
        email_service.enviar_codigo_recuperacion(
            usuario.correo, usuario.nombre, codigo
        )
    except email_service.EmailServiceError as exc:
        _CODIGOS_RECUPERACION.pop(correo_norm, None)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return {
        "ok": True,
        "mensaje": "Te enviamos un código de 6 dígitos a tu correo electrónico.",
    }


def confirmar_recuperacion_contrasena(
    db: Session, correo: str, codigo: str, nueva_contrasena: str
) -> dict[str, Any]:
    """
    Valida el código de recuperación (vigencia 15 min, máximo 5 intentos fallidos)
    y actualiza la contraseña en PostgreSQL usando SHA-256.
    """
    correo_norm = str(correo or "").strip().lower()
    codigo_norm = str(codigo or "").strip()

    registro = _CODIGOS_RECUPERACION.get(correo_norm)
    if not registro:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No existe una solicitud de recuperación activa para este correo. Solicita un nuevo código.",
        )

    if time.time() > float(registro["expira_en"]):
        _CODIGOS_RECUPERACION.pop(correo_norm, None)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código de recuperación ha expirado. Solicita uno nuevo.",
        )

    intentos = int(registro.get("intentos", 0))
    if intentos >= RECUPERACION_MAX_INTENTOS:
        _CODIGOS_RECUPERACION.pop(correo_norm, None)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Superaste el máximo de intentos permitidos. Solicita un nuevo código.",
        )

    if not secrets.compare_digest(codigo_norm, str(registro["codigo"])):
        intentos += 1
        registro["intentos"] = intentos
        if intentos >= RECUPERACION_MAX_INTENTOS:
            _CODIGOS_RECUPERACION.pop(correo_norm, None)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Superaste el máximo de intentos permitidos. Solicita un nuevo código.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El código de verificación es incorrecto.",
        )

    if not nueva_contrasena or len(nueva_contrasena) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe tener al menos 6 caracteres.",
        )

    usuario = usuario_repository.obtener_por_correo(db, correo_norm)
    if not usuario:
        _CODIGOS_RECUPERACION.pop(correo_norm, None)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe ninguna cuenta registrada con ese correo electrónico.",
        )

    if usuario.estado != EstadoUsuario.ACTIVO:
        _CODIGOS_RECUPERACION.pop(correo_norm, None)
        estado_actual = (
            usuario.estado.value
            if isinstance(usuario.estado, EstadoUsuario)
            else usuario.estado
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"La cuenta del usuario se encuentra en estado {estado_actual}.",
        )

    nuevo_hash = _encriptar_contrasena(nueva_contrasena)
    usuario_repository.actualizar_contrasena_usuario(
        db, usuario.id_usuario, nuevo_hash
    )
    _CODIGOS_RECUPERACION.pop(correo_norm, None)

    return {
        "ok": True,
        "mensaje": "Contraseña actualizada correctamente. Ya puedes iniciar sesión.",
    }
