import hashlib
import hmac
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Optional

import bcrypt
from dotenv import load_dotenv
from fastapi import HTTPException, status
from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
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
from backend.services import auth_security, email_service

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
RECUPERACION_TTL_SEG = 900
RECUPERACION_COOLDOWN_SEG = 60
RECUPERACION_MAX_INTENTOS = 5
MENSAJE_RECUPERACION_GENERICO = (
    "Si el correo está registrado, recibirás un código de 6 dígitos."
)

# Almacenamiento protegido en memoria con TTL de 15 minutos y hashes HMAC
_CODIGOS_RECUPERACION: dict[str, dict[str, Any]] = {}
_CODIGOS_LOCK = threading.Lock()


def _es_hash_bcrypt(valor: str) -> bool:
    return isinstance(valor, str) and valor.startswith(("$2a$", "$2b$", "$2y$"))


def _es_hash_sha256_legado(valor: str) -> bool:
    if not isinstance(valor, str) or len(valor) != 64:
        return False
    return all(c in "0123456789abcdefABCDEF" for c in valor)


def _encriptar_contrasena(contrasena_plana: str) -> str:
    """Genera un hash seguro con bcrypt (cost factor 12), validando el límite de 72 bytes UTF-8."""
    contrasena_bytes = contrasena_plana.encode("utf-8")
    if len(contrasena_bytes) > 72:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La contraseña no puede superar los 72 bytes en formato UTF-8.",
        )
    return bcrypt.hashpw(
        contrasena_bytes,
        bcrypt.gensalt(rounds=12),
    ).decode("utf-8")


def _verificar_contrasena(contrasena_plana: str, contrasena_guardada: str) -> bool:
    """Verifica la contraseña contra bcrypt o hash SHA-256 legado (sin texto plano ni backdoors)."""
    if not contrasena_plana or not contrasena_guardada:
        return False
    if _es_hash_bcrypt(contrasena_guardada):
        try:
            return bcrypt.checkpw(
                contrasena_plana.encode("utf-8"),
                contrasena_guardada.encode("utf-8"),
            )
        except ValueError:
            return False
    if _es_hash_sha256_legado(contrasena_guardada):
        hash_sha256 = hashlib.sha256(contrasena_plana.encode("utf-8")).hexdigest()
        return hmac.compare_digest(hash_sha256, contrasena_guardada.lower())
    return False


def _hash_codigo_recuperacion(correo_norm: str, codigo: str) -> str:
    """Calcula un HMAC-SHA256 para almacenar el código OTP sin guardarlo en texto plano."""
    secreto = auth_security._obtener_jwt_secret().encode("utf-8")
    mensaje = f"{correo_norm}:{codigo}".encode("utf-8")
    return hmac.new(secreto, mensaje, hashlib.sha256).hexdigest()


def _limpiar_codigos_expirados(ahora: float) -> None:
    """Elimina entradas expiradas (debe llamarse con `_CODIGOS_LOCK` adquirido)."""
    expirados = [
        correo
        for correo, reg in _CODIGOS_RECUPERACION.items()
        if ahora > float(reg.get("expira_en", 0.0))
    ]
    for correo in expirados:
        _CODIGOS_RECUPERACION.pop(correo, None)


def registrar_usuario(db: Session, datos: UsuarioCrear) -> Usuario:
    """Caso de Uso DSS01P: Registra un nuevo pasajero validando correo único y forzando RolId.PASAJERO."""
    correo_norm = datos.correo.strip().lower()
    existente = usuario_repository.obtener_por_correo(db, correo_norm)
    if existente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico ya se encuentra registrado.",
        )

    id_rol_pasajero = int(RolId.PASAJERO)
    rol = usuario_repository.obtener_rol_por_id(db, id_rol_pasajero)
    if not rol:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El rol con id {id_rol_pasajero} no existe.",
        )

    datos.correo = correo_norm
    contrasena_hash = _encriptar_contrasena(datos.contrasena)
    return usuario_repository.crear_usuario(
        db,
        nombre=datos.nombre,
        correo=correo_norm,
        contrasena_hash=contrasena_hash,
        id_rol=id_rol_pasajero,
        telefono=datos.telefono,
        fecha_nacimiento=datos.fecha_nacimiento,
    )


def autenticar_usuario(db: Session, credenciales: UsuarioLogin) -> Usuario:
    """Caso de Uso DSS02P: Valida credenciales y migra hashes SHA-256 legados a bcrypt."""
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

    if _es_hash_sha256_legado(usuario.contrasena):
        nuevo_hash = _encriptar_contrasena(credenciales.contrasena)
        usuario_actualizado = usuario_repository.actualizar_contrasena_usuario(
            db, usuario.id_usuario, nuevo_hash
        )
        if usuario_actualizado is not None:
            usuario = usuario_actualizado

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
    """Verifica el id_token criptográficamente con google-auth y exige GOOGLE_CLIENT_ID."""
    google_client_id = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    clientes_permitidos = [
        c.strip() for c in google_client_id.split(",") if c.strip()
    ]
    if not clientes_permitidos:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="La autenticación con Google no está configurada en el servidor.",
        )

    token_limpio = str(id_token or "").strip()
    if len(token_limpio) < 20:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google no es válido.",
        )

    audience = clientes_permitidos[0] if len(clientes_permitidos) == 1 else None
    try:
        payload = google_id_token.verify_oauth2_token(
            token_limpio,
            google_requests.Request(),
            audience=audience,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google es inválido o ha expirado.",
        ) from exc
    except (GoogleAuthError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo verificar la cuenta con Google. Inténtalo nuevamente.",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google no es válido.",
        )

    iss = str(payload.get("iss") or "").strip()
    if iss not in GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El emisor del token de Google no es válido.",
        )

    aud = str(payload.get("aud") or "").strip()
    if aud not in clientes_permitidos:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El token de Google no corresponde a esta aplicación.",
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
    Genera un código de 6 dígitos con vigencia de 15 minutos, cooldown de 60s y hash HMAC-SHA256,
    devolviendo siempre una respuesta genérica 200 OK para evitar enumeración de usuarios.
    """
    correo_norm = str(correo or "").strip().lower()
    ahora = time.time()

    with _CODIGOS_LOCK:
        _limpiar_codigos_expirados(ahora)
        previo = _CODIGOS_RECUPERACION.get(correo_norm)
        if previo and (ahora - float(previo.get("solicitado_en", 0.0))) < RECUPERACION_COOLDOWN_SEG:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Espera unos segundos antes de solicitar un nuevo código de recuperación.",
            )

    usuario = usuario_repository.obtener_por_correo(db, correo_norm)
    if not usuario or usuario.estado != EstadoUsuario.ACTIVO:
        with _CODIGOS_LOCK:
            _CODIGOS_RECUPERACION[correo_norm] = {
                "codigo_hash": None,
                "expira_en": ahora + RECUPERACION_COOLDOWN_SEG,
                "solicitado_en": ahora,
                "intentos": 0,
            }
        return {"ok": True, "mensaje": MENSAJE_RECUPERACION_GENERICO}

    codigo = f"{secrets.randbelow(1000000):06d}"
    codigo_hash = _hash_codigo_recuperacion(correo_norm, codigo)
    with _CODIGOS_LOCK:
        _CODIGOS_RECUPERACION[correo_norm] = {
            "codigo_hash": codigo_hash,
            "expira_en": ahora + RECUPERACION_TTL_SEG,
            "solicitado_en": ahora,
            "intentos": 0,
            "id_usuario": usuario.id_usuario,
        }

    try:
        email_service.enviar_codigo_recuperacion(
            usuario.correo, usuario.nombre, codigo
        )
    except email_service.EmailServiceError as exc:
        with _CODIGOS_LOCK:
            _CODIGOS_RECUPERACION.pop(correo_norm, None)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    return {"ok": True, "mensaje": MENSAJE_RECUPERACION_GENERICO}


def confirmar_recuperacion_contrasena(
    db: Session, correo: str, codigo: str, nueva_contrasena: str
) -> dict[str, Any]:
    """
    Valida el código de recuperación (vigencia 15 min, máximo 5 intentos fallidos)
    y actualiza la contraseña en PostgreSQL usando bcrypt.
    """
    correo_norm = str(correo or "").strip().lower()
    codigo_norm = str(codigo or "").strip()
    ahora = time.time()

    with _CODIGOS_LOCK:
        _limpiar_codigos_expirados(ahora)
        registro = _CODIGOS_RECUPERACION.get(correo_norm)
        if not registro or not registro.get("codigo_hash"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No existe una solicitud de recuperación activa para este correo. Solicita un nuevo código.",
            )

        if ahora > float(registro["expira_en"]):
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

        hash_entrante = _hash_codigo_recuperacion(correo_norm, codigo_norm)
        if not hmac.compare_digest(hash_entrante, str(registro["codigo_hash"])):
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
        with _CODIGOS_LOCK:
            _CODIGOS_RECUPERACION.pop(correo_norm, None)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existe ninguna cuenta registrada con ese correo electrónico.",
        )

    if usuario.estado != EstadoUsuario.ACTIVO:
        with _CODIGOS_LOCK:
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
    with _CODIGOS_LOCK:
        _CODIGOS_RECUPERACION.pop(correo_norm, None)

    return {
        "ok": True,
        "mensaje": "Contraseña actualizada correctamente. Ya puedes iniciar sesión.",
    }
