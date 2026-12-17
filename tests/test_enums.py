from datetime import datetime
from decimal import Decimal
from enum import Enum

import pytest
from pydantic import ValidationError

import backend.models as models_pkg
from backend.database.repository import viaje_repository
from backend.main import app
from backend.models import (
    EstadoBusqueda,
    EstadoComision,
    EstadoConfiguracion,
    EstadoOferta,
    EstadoPlataforma,
    EstadoUsuario,
    EstadoViaje,
)
from backend.models.viaje import Viaje
from backend.schemas.busqueda import (
    BusquedaRespuesta,
    ConductorRespuesta,
    OfertaRespuesta,
    PlataformaRespuesta,
    VehiculoRespuesta,
)
from backend.schemas.comision import (
    ComisionRespuesta,
    ConfiguracionComisionCrear,
    ConfiguracionComisionRespuesta,
)
from backend.schemas.usuario import UsuarioEstadoActualizar, UsuarioRespuesta
from backend.schemas.viaje import ViajeActualizarEstado, ViajeRespuesta
from backend.services import viaje_service


def test_enums_exportados_y_valores_alineados_con_schema():
    """Verifica que las 7 enumeraciones existan, hereden de (str, Enum), se exporten y coincidan con schema.sql."""
    esperados = {
        "EstadoUsuario": (EstadoUsuario, {"ACTIVO", "INACTIVO", "SUSPENDIDO"}),
        "EstadoPlataforma": (EstadoPlataforma, {"ACTIVO", "INACTIVO"}),
        "EstadoBusqueda": (
            EstadoBusqueda,
            {"PENDIENTE", "PROCESANDO", "COMPLETADA", "SIN_RESULTADOS", "ERROR"},
        ),
        "EstadoOferta": (
            EstadoOferta,
            {"DISPONIBLE", "SELECCIONADA", "NO_DISPONIBLE", "EXPIRADA"},
        ),
        "EstadoViaje": (
            EstadoViaje,
            {"SOLICITADO", "ACEPTADO", "EN_CURSO", "COMPLETADO", "CANCELADO"},
        ),
        "EstadoConfiguracion": (EstadoConfiguracion, {"ACTIVA", "INACTIVA"}),
        "EstadoComision": (EstadoComision, {"GENERADA", "PAGADA", "ANULADA"}),
    }

    for nombre, (enum_cls, valores_esperados) in esperados.items():
        assert issubclass(enum_cls, str)
        assert issubclass(enum_cls, Enum)
        assert nombre in models_pkg.__all__
        assert getattr(models_pkg, nombre) is enum_cls
        assert {item.value for item in enum_cls} == valores_esperados
        for item in enum_cls:
            assert item == item.value


def test_esquemas_usuario_validan_estado_enum():
    """Valida aceptación de EstadoUsuario y rechazo de cadenas inválidas en esquemas de Usuario."""
    act_enum = UsuarioEstadoActualizar(estado=EstadoUsuario.SUSPENDIDO)
    act_str = UsuarioEstadoActualizar(estado="ACTIVO")
    assert act_enum.estado is EstadoUsuario.SUSPENDIDO
    assert act_str.estado is EstadoUsuario.ACTIVO

    with pytest.raises(ValidationError):
        UsuarioEstadoActualizar(estado="BLOQUEADO")

    resp = UsuarioRespuesta(
        id_usuario=1,
        nombre="Ana Torres",
        correo="ana@correo.com",
        fecha_registro=datetime.now(),
        estado=EstadoUsuario.INACTIVO,
        id_rol=1,
    )
    assert resp.estado is EstadoUsuario.INACTIVO

    with pytest.raises(ValidationError):
        UsuarioRespuesta(
            id_usuario=1,
            nombre="Ana Torres",
            correo="ana@correo.com",
            fecha_registro=datetime.now(),
            estado="ELIMINADO",
            id_rol=1,
        )


def test_esquemas_busqueda_validan_estados_enum():
    """Valida EstadoPlataforma, EstadoOferta y EstadoBusqueda en esquemas de Búsqueda."""
    plat = PlataformaRespuesta(
        id_plataforma=1, nombre="Uber", estado=EstadoPlataforma.ACTIVO
    )
    assert plat.estado is EstadoPlataforma.ACTIVO

    with pytest.raises(ValidationError):
        PlataformaRespuesta(id_plataforma=1, nombre="Uber", estado="PAUSADA")

    oferta = OfertaRespuesta(
        id_oferta=1,
        precio_estimado=Decimal("7500.00"),
        tiempo_estimado=5,
        distancia=Decimal("2.50"),
        fecha_hora_respuesta=datetime.now(),
        estado=EstadoOferta.DISPONIBLE,
        id_busqueda=1,
        plataforma=plat,
        conductor=ConductorRespuesta(id_conductor=1, nombre="Carlos"),
        vehiculo=VehiculoRespuesta(
            id_vehiculo=1, placa="CTG123", marca="Kia", modelo="Picanto", tipo="carro"
        ),
    )
    assert oferta.estado is EstadoOferta.DISPONIBLE

    with pytest.raises(ValidationError):
        OfertaRespuesta(
            id_oferta=1,
            precio_estimado=Decimal("7500.00"),
            tiempo_estimado=5,
            distancia=Decimal("2.50"),
            fecha_hora_respuesta=datetime.now(),
            estado="RESERVADA",
            id_busqueda=1,
            plataforma=plat,
            conductor=ConductorRespuesta(id_conductor=1, nombre="Carlos"),
            vehiculo=VehiculoRespuesta(
                id_vehiculo=1,
                placa="CTG123",
                marca="Kia",
                modelo="Picanto",
                tipo="carro",
            ),
        )

    busqueda = BusquedaRespuesta(
        id_busqueda=1,
        origen="Centro",
        destino="Bocagrande",
        fecha_hora=datetime.now(),
        estado=EstadoBusqueda.COMPLETADA,
        id_usuario=1,
        ofertas=[oferta],
    )
    assert busqueda.estado is EstadoBusqueda.COMPLETADA

    with pytest.raises(ValidationError):
        BusquedaRespuesta(
            id_busqueda=1,
            origen="Centro",
            destino="Bocagrande",
            fecha_hora=datetime.now(),
            estado="TERMINADA",
            id_usuario=1,
        )


def test_esquemas_viaje_y_comision_validan_estados_enum():
    """Valida EstadoViaje, EstadoConfiguracion y EstadoComision en Viaje y Comisión."""
    viaje_act = ViajeActualizarEstado(estado=EstadoViaje.COMPLETADO)
    assert viaje_act.estado is EstadoViaje.COMPLETADO
    with pytest.raises(ValidationError):
        ViajeActualizarEstado(estado="FINALIZADO")

    viaje_resp = ViajeRespuesta(
        id_viaje=1, estado=EstadoViaje.EN_CURSO, id_oferta=1
    )
    assert viaje_resp.estado is EstadoViaje.EN_CURSO
    with pytest.raises(ValidationError):
        ViajeRespuesta(id_viaje=1, estado="EN_ESPERA", id_oferta=1)

    cfg_default = ConfiguracionComisionCrear(
        porcentaje=Decimal("5.50"),
        fecha_inicio=datetime.now(),
        id_administrador=2,
    )
    assert cfg_default.estado is EstadoConfiguracion.ACTIVA
    with pytest.raises(ValidationError):
        ConfiguracionComisionCrear(
            porcentaje=Decimal("5.50"),
            fecha_inicio=datetime.now(),
            estado="ACTIVO",
            id_administrador=2,
        )

    cfg_resp = ConfiguracionComisionRespuesta(
        id_configuracion=1,
        porcentaje=Decimal("5.50"),
        fecha_inicio=datetime.now(),
        estado=EstadoConfiguracion.INACTIVA,
        id_administrador=2,
    )
    assert cfg_resp.estado is EstadoConfiguracion.INACTIVA
    with pytest.raises(ValidationError):
        ConfiguracionComisionRespuesta(
            id_configuracion=1,
            porcentaje=Decimal("5.50"),
            fecha_inicio=datetime.now(),
            estado="ELIMINADA",
            id_administrador=2,
        )

    com_resp = ComisionRespuesta(
        id_comision=1,
        porcentaje_aplicado=Decimal("5.50"),
        fecha_generacion=datetime.now(),
        estado=EstadoComision.GENERADA,
        id_viaje=1,
        id_configuracion=1,
    )
    assert com_resp.estado is EstadoComision.GENERADA
    with pytest.raises(ValidationError):
        ComisionRespuesta(
            id_comision=1,
            porcentaje_aplicado=Decimal("5.50"),
            fecha_generacion=datetime.now(),
            estado="PENDIENTE",
            id_viaje=1,
            id_configuracion=1,
        )


def test_transiciones_viaje_y_persistencia_str_en_repositorio():
    """Verifica máquina de estados con EstadoViaje y guardado de cadena pura (.value) en BD."""
    assert set(viaje_service.TRANSICIONES_VIAJE.keys()) == set(EstadoViaje)
    assert EstadoViaje.COMPLETADO in viaje_service.TRANSICIONES_VIAJE[EstadoViaje.EN_CURSO]
    assert viaje_service.TRANSICIONES_VIAJE[EstadoViaje.COMPLETADO] == set()

    class DummySession:
        def commit(self):
            pass

        def refresh(self, obj):
            pass

    viaje_db = Viaje(
        id_viaje=99, id_oferta=1, estado=EstadoViaje.SOLICITADO.value
    )
    datos = ViajeActualizarEstado(estado=EstadoViaje.COMPLETADO)
    actualizado = viaje_repository.actualizar_estado_viaje(
        DummySession(), viaje_db, datos.model_dump(exclude_unset=True)
    )
    assert type(actualizado.estado) is str
    assert actualizado.estado == "COMPLETADO"


def test_openapi_schema_incluye_enums_sin_errores():
    """Verifica que FastAPI genere el esquema OpenAPI con las definiciones Estado*."""
    spec = app.openapi()
    schemas = spec.get("components", {}).get("schemas", {})
    for nombre in (
        "EstadoUsuario",
        "EstadoPlataforma",
        "EstadoBusqueda",
        "EstadoOferta",
        "EstadoViaje",
        "EstadoConfiguracion",
        "EstadoComision",
    ):
        assert nombre in schemas
        assert "enum" in schemas[nombre]
