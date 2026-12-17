from datetime import date
from typing import Any, Optional

from sqlalchemy.orm import Session, joinedload

from backend.models.enums import EstadoUsuario
from backend.models.usuario import Rol, Usuario


def obtener_rol_por_id(db: Session, id_rol: int) -> Optional[Rol]:
    """Busca un rol por su identificador único."""
    return db.query(Rol).filter(Rol.id_rol == id_rol).first()


def obtener_por_id(db: Session, id_usuario: int) -> Optional[Usuario]:
    """Busca un usuario en PostgreSQL por su llave primaria (id_usuario)."""
    return (
        db.query(Usuario)
        .options(joinedload(Usuario.rol))
        .filter(Usuario.id_usuario == id_usuario)
        .first()
    )


def obtener_por_correo(db: Session, correo: str) -> Optional[Usuario]:
    """Busca un usuario por su correo electrónico único (útil en DSS01P y DSS02P)."""
    return (
        db.query(Usuario)
        .options(joinedload(Usuario.rol))
        .filter(Usuario.correo == correo)
        .first()
    )


def listar_usuarios(
    db: Session,
    id_rol: Optional[int] = None,
    estado: Optional[EstadoUsuario | str] = None,
) -> list[Usuario]:
    """Lista todos los usuarios registrados ordenados por ID (para el Administrador)."""
    consulta = db.query(Usuario).options(joinedload(Usuario.rol))
    if id_rol is not None:
        consulta = consulta.filter(Usuario.id_rol == id_rol)
    if estado is not None:
        estado_valor = (
            estado.value if isinstance(estado, EstadoUsuario) else estado.strip().upper()
        )
        consulta = consulta.filter(Usuario.estado == estado_valor)
    return consulta.order_by(Usuario.id_usuario.asc()).all()


def crear_usuario(
    db: Session,
    *,
    nombre: str,
    correo: str,
    contrasena_hash: str,
    id_rol: int,
    telefono: Optional[str] = None,
    fecha_nacimiento: Optional[date] = None,
    commit: bool = True,
) -> Usuario:
    """Inserta un nuevo usuario en la tabla 'usuario' (DSS01P)."""
    nuevo_usuario = Usuario(
        nombre=nombre,
        correo=correo,
        contrasena=contrasena_hash,
        telefono=telefono,
        fecha_nacimiento=fecha_nacimiento,
        id_rol=id_rol,
    )
    db.add(nuevo_usuario)
    if commit:
        db.commit()
        db.refresh(nuevo_usuario)
    else:
        db.flush()
    return nuevo_usuario


def actualizar_usuario(
    db: Session,
    usuario_db: Usuario,
    campos: dict[str, Any],
    commit: bool = True,
) -> Usuario:
    """Actualiza los campos del perfil de un usuario existente (DSS03P)."""
    for campo, valor in campos.items():
        setattr(usuario_db, campo, valor)

    if commit:
        db.commit()
        db.refresh(usuario_db)
    else:
        db.flush()
    return usuario_db


def actualizar_estado_usuario(
    db: Session,
    usuario_db: Usuario,
    nuevo_estado: EstadoUsuario | str,
    commit: bool = True,
) -> Usuario:
    """Actualiza el estado de un usuario ('ACTIVO', 'INACTIVO', 'SUSPENDIDO')."""
    usuario_db.estado = (
        nuevo_estado.value if isinstance(nuevo_estado, EstadoUsuario) else nuevo_estado
    )
    if commit:
        db.commit()
        db.refresh(usuario_db)
    else:
        db.flush()
    return usuario_db


def actualizar_contrasena_usuario(
    db: Session,
    id_usuario: int,
    contrasena_hash: str,
    commit: bool = True,
) -> Optional[Usuario]:
    """Actualiza el hash de la contraseña de un usuario existente en PostgreSQL."""
    usuario_db = obtener_por_id(db, id_usuario)
    if not usuario_db:
        return None
    usuario_db.contrasena = contrasena_hash
    if commit:
        db.commit()
        db.refresh(usuario_db)
    else:
        db.flush()
    return usuario_db
