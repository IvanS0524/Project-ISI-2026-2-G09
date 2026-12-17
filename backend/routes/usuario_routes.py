from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database.conexion import get_db
from backend.models.enums import EstadoUsuario, RolId
from backend.models.usuario import Usuario
from backend.schemas.usuario import (
    AuthRespuesta,
    GoogleAuthSolicitud,
    RecuperacionConfirmar,
    RecuperacionSolicitar,
    UsuarioActualizar,
    UsuarioCrear,
    UsuarioEstadoActualizar,
    UsuarioLogin,
    UsuarioRespuesta,
)
from backend.services import auth_security, usuario_service

router = APIRouter(prefix="/usuarios", tags=["Usuarios y Autenticación"])


def _respuesta_auth(usuario: Usuario) -> AuthRespuesta:
    """Construye la respuesta autenticada preservando campos de usuario y token JWT."""
    usuario_resp = UsuarioRespuesta.model_validate(usuario)
    return AuthRespuesta(
        **usuario_resp.model_dump(),
        access_token=auth_security.crear_access_token(usuario),
        token_type="bearer",
    )


@router.get(
    "/",
    response_model=list[UsuarioRespuesta],
    status_code=status.HTTP_200_OK,
    summary="Listar todos los usuarios (Administrador)",
)
def listar_usuarios(
    id_rol: Optional[int] = Query(default=None),
    estado: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_admin: Usuario = Depends(auth_security.require_admin),
):
    """Lista todos los usuarios registrados, permitiendo filtrar opcionalmente por rol o estado."""
    return usuario_service.listar_todos_los_usuarios(
        db, id_rol=id_rol, estado=estado
    )


@router.post(
    "/registro",
    response_model=AuthRespuesta,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo usuario pasajero (DSS01P)",
)
def registrar_usuario(
    datos: UsuarioCrear, db: Session = Depends(get_db)
):
    """Registra un nuevo pasajero validando que el correo sea único y emite JWT."""
    usuario = usuario_service.registrar_usuario(db, datos)
    return _respuesta_auth(usuario)


@router.post(
    "/login",
    response_model=AuthRespuesta,
    status_code=status.HTTP_200_OK,
    summary="Iniciar sesión (DSS02P)",
)
def iniciar_sesion(
    credenciales: UsuarioLogin, db: Session = Depends(get_db)
):
    """Autentica las credenciales del usuario y devuelve su perfil junto al JWT."""
    usuario = usuario_service.autenticar_usuario(db, credenciales)
    return _respuesta_auth(usuario)


@router.post(
    "/auth/google",
    response_model=AuthRespuesta,
    status_code=status.HTTP_200_OK,
    summary="Autenticar o registrar usuario con Google OAuth 2.0",
)
def autenticar_con_google(
    datos: GoogleAuthSolicitud, db: Session = Depends(get_db)
):
    """Verifica el id_token de Google, autentica o registra al pasajero y emite JWT."""
    usuario = usuario_service.autenticar_con_google(db, datos.id_token)
    return _respuesta_auth(usuario)


@router.post(
    "/recuperar/solicitar",
    status_code=status.HTTP_200_OK,
    summary="Solicitar código de recuperación de contraseña por correo",
)
def solicitar_recuperacion(
    datos: RecuperacionSolicitar, db: Session = Depends(get_db)
):
    """Genera un código de 6 dígitos con vigencia de 15 minutos y lo envía vía Brevo."""
    return usuario_service.solicitar_recuperacion_contrasena(db, datos.correo)


@router.post(
    "/recuperar/confirmar",
    status_code=status.HTTP_200_OK,
    summary="Confirmar código de recuperación y actualizar contraseña",
)
def confirmar_recuperacion(
    datos: RecuperacionConfirmar, db: Session = Depends(get_db)
):
    """Valida el código de 6 dígitos y actualiza el hash SHA-256 de la contraseña en RDS."""
    return usuario_service.confirmar_recuperacion_contrasena(
        db, datos.correo, datos.codigo, datos.nueva_contrasena
    )


@router.get(
    "/{id_usuario}",
    response_model=UsuarioRespuesta,
    status_code=status.HTTP_200_OK,
    summary="Consultar perfil de usuario (DSS03P)",
)
def obtener_perfil(
    id_usuario: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(auth_security.get_current_user),
):
    """Obtiene la información del perfil de un usuario (propietario o Administrador)."""
    auth_security.verificar_propietario_o_admin(current_user, id_usuario)
    return usuario_service.obtener_perfil_usuario(db, id_usuario)


@router.put(
    "/{id_usuario}",
    response_model=UsuarioRespuesta,
    status_code=status.HTTP_200_OK,
    summary="Actualizar perfil de usuario (DSS03P)",
)
def actualizar_perfil(
    id_usuario: int,
    datos: UsuarioActualizar,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(auth_security.get_current_user),
):
    """Actualiza los datos básicos del perfil del usuario (propietario o Administrador)."""
    auth_security.verificar_propietario_o_admin(current_user, id_usuario)
    return usuario_service.actualizar_perfil_usuario(db, id_usuario, datos)


@router.patch(
    "/{id_usuario}/estado",
    response_model=UsuarioRespuesta,
    status_code=status.HTTP_200_OK,
    summary="Actualizar estado de un usuario (ACTIVO, INACTIVO, SUSPENDIDO)",
)
def actualizar_estado_usuario(
    id_usuario: int,
    datos: UsuarioEstadoActualizar,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(auth_security.get_current_user),
):
    """Permite al administrador cambiar el estado de cualquier usuario, o al pasajero desactivar su propia cuenta."""
    if int(current_user.id_rol) != int(RolId.ADMINISTRADOR):
        if int(current_user.id_usuario) != int(id_usuario) or datos.estado != EstadoUsuario.INACTIVO:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo un administrador puede cambiar el estado de terceros o suspender/reactivar cuentas.",
            )
    return usuario_service.cambiar_estado_usuario(db, id_usuario, datos)