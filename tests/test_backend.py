import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import DataError, IntegrityError

import backend.services as services_pkg
from backend.database.conexion import get_db
from backend.main import app, manejar_error_datos, manejar_error_integridad, obtener_cors_origins
from backend.models import (
    PLATAFORMAS_SOPORTADAS,
    EstadoComision,
    EstadoConfiguracion,
    EstadoOferta,
    EstadoUsuario,
    EstadoViaje,
    PlataformaSoportada,
    RolId,
    TipoVehiculo,
)
from backend.models.viaje import Viaje
from backend.schemas.busqueda import BusquedaCrear
from backend.schemas.comision import (
    ComisionRespuesta,
    ConfiguracionComisionCrear,
)
from backend.schemas.usuario import UsuarioBase, UsuarioCrear, UsuarioLogin
from backend.schemas.viaje import ViajeActualizarEstado, ViajeCrear, ViajeRespuesta
from backend.services import (
    auth_security,
    busqueda_service,
    comision_service,
    lugar_ia_service,
    usuario_service,
    viaje_service,
)


def _asgi_request(
    method: str,
    path: str,
    body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict | list | None]:
    """Ejecuta una petición HTTP ASGI sin depender de httpx."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    req_headers: list[tuple[bytes, bytes]] = []
    if body is not None:
        req_headers.append((b"content-type", b"application/json"))
    for k, v in (headers or {}).items():
        req_headers.append((k.lower().encode("ascii"), v.encode("ascii")))

    async def _run():
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method.upper(),
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "headers": req_headers,
            "client": ("127.0.0.1", 12345),
            "server": ("127.0.0.1", 8000),
        }
        status_code = 500
        resp_body = bytearray()

        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.request", "body": b"", "more_body": False}
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}

        async def send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            elif message["type"] == "http.response.body":
                resp_body.extend(message.get("body", b""))

        await app(scope, receive, send)
        texto = resp_body.decode("utf-8") if resp_body else ""
        return status_code, json.loads(texto) if texto else None

    return asyncio.run(_run())


def _asgi_get(path: str) -> tuple[int, dict]:
    status_code, payload = _asgi_request("GET", path)
    return status_code, payload  # type: ignore[return-value]


def test_health_endpoint_y_openapi():
    """Verifica GET /health -> 200 y su presencia en el esquema OpenAPI."""
    status_code, payload = _asgi_get("/health")
    assert status_code == 200
    assert payload == {"status": "ok", "service": "UniX Driver API"}

    spec = app.openapi()
    assert "/health" in spec["paths"]
    assert "/" in spec["paths"]


def test_exception_handlers_globales_sqlalchemy():
    """Verifica que IntegrityError -> 409 y DataError -> 422."""
    resp_int = asyncio.run(
        manejar_error_integridad(None, IntegrityError("stmt", {}, Exception("dup")))
    )
    assert resp_int.status_code == 409
    assert "integridad" in json.loads(resp_int.body.decode("utf-8"))["detail"].lower()

    resp_data = asyncio.run(
        manejar_error_datos(None, DataError("stmt", {}, Exception("overflow")))
    )
    assert resp_data.status_code == 422
    assert "formato" in json.loads(resp_data.body.decode("utf-8"))["detail"].lower()


@pytest.mark.parametrize(
    "estado_terminal",
    [EstadoViaje.COMPLETADO, EstadoViaje.CANCELADO],
)
@pytest.mark.parametrize(
    "estado_destino",
    [EstadoViaje.COMPLETADO, EstadoViaje.CANCELADO, EstadoViaje.EN_CURSO],
)
def test_actualizar_estado_viaje_rechaza_409_en_estado_terminal(
    monkeypatch, estado_terminal, estado_destino
):
    """Cualquier PATCH sobre viaje COMPLETADO o CANCELADO (incluso mismo estado) devuelve 409."""
    viaje_terminal = Viaje(
        id_viaje=7,
        id_oferta=1,
        estado=estado_terminal.value,
        precio_final=Decimal("12000.00"),
        fecha_hora_inicio=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=15),
        fecha_hora_fin=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    monkeypatch.setattr(viaje_service, "obtener_viaje", lambda db, vid: viaje_terminal)

    with pytest.raises(HTTPException) as exc:
        viaje_service.actualizar_estado_viaje(
            None, 7, ViajeActualizarEstado(estado=estado_destino)
        )
    assert exc.value.status_code == 409


def test_actualizar_estado_viaje_rechaza_422_si_fecha_fin_anterior_a_inicio(monkeypatch):
    """Valida fecha_hora_fin >= fecha_hora_inicio lanzando HTTP 422 antes de ir a BD."""
    inicio = datetime(2026, 11, 20, 14, 30, 0)
    viaje = Viaje(
        id_viaje=8,
        id_oferta=2,
        estado=EstadoViaje.EN_CURSO.value,
        fecha_hora_inicio=inicio,
    )
    monkeypatch.setattr(viaje_service, "obtener_viaje", lambda db, vid: viaje)

    with pytest.raises(HTTPException) as exc:
        viaje_service.actualizar_estado_viaje(
            None,
            8,
            ViajeActualizarEstado(
                estado=EstadoViaje.COMPLETADO,
                fecha_hora_fin=datetime(2026, 11, 20, 14, 25, 0, tzinfo=timezone.utc),
            ),
        )
    assert exc.value.status_code == 422


def test_comision_respuesta_monto_calculado_anulada_es_cero():
    """ComisionRespuesta.monto_calculado debe retornar 0.00 cuando estado == ANULADA."""
    viaje = ViajeRespuesta(
        id_viaje=1,
        estado=EstadoViaje.COMPLETADO,
        precio_final=Decimal("20000.00"),
        id_oferta=1,
    )
    com_anulada = ComisionRespuesta(
        id_comision=1,
        porcentaje_aplicado=Decimal("5.50"),
        fecha_generacion=datetime.now(timezone.utc).replace(tzinfo=None),
        estado=EstadoComision.ANULADA,
        id_viaje=1,
        id_configuracion=1,
        viaje=viaje,
    )
    assert com_anulada.monto_calculado == Decimal("0.00")

    com_generada = ComisionRespuesta(
        id_comision=2,
        porcentaje_aplicado=Decimal("5.50"),
        fecha_generacion=datetime.now(timezone.utc).replace(tzinfo=None),
        estado=EstadoComision.GENERADA,
        id_viaje=1,
        id_configuracion=1,
        viaje=viaje,
    )
    assert com_generada.monto_calculado == Decimal("1100.00")


def test_fechas_naive_vs_aware_sin_typeerror(monkeypatch):
    """Normaliza fechas aware (UTC / offset) vs naive en comision_service y viaje_service."""
    bogota_tz = timezone(timedelta(hours=-5))
    monkeypatch.setattr(
        comision_service.usuario_repository,
        "obtener_por_id",
        lambda db, uid: SimpleNamespace(id_usuario=uid, id_rol=RolId.ADMINISTRADOR),
    )
    capturado = {}

    def fake_crear_config(db, **kwargs):
        capturado.update(kwargs)
        return SimpleNamespace(id_configuracion=10, **kwargs)

    monkeypatch.setattr(
        comision_service.comision_repository,
        "crear_configuracion_comision",
        fake_crear_config,
    )
    monkeypatch.setattr(
        comision_service.comision_repository,
        "confirmar_transaccion",
        lambda db, *objs: None,
    )

    # fecha_inicio aware (-05:00 -> 15:00 UTC) y fecha_fin naive posterior (16:00 UTC)
    cfg = ConfiguracionComisionCrear(
        porcentaje=Decimal("6.00"),
        fecha_inicio=datetime(2026, 12, 1, 10, 0, 0, tzinfo=bogota_tz),
        fecha_fin=datetime(2026, 12, 1, 16, 0, 0),
        estado=EstadoConfiguracion.ACTIVA,
        id_administrador=4,
    )
    res_cfg = comision_service.crear_nueva_configuracion(None, cfg)
    assert res_cfg.fecha_inicio.tzinfo is None
    assert res_cfg.fecha_fin.tzinfo is None
    assert capturado["fecha_inicio"] == datetime(2026, 12, 1, 15, 0, 0)

    # viaje_service con inicio naive y fin aware UTC posterior
    viaje = Viaje(
        id_viaje=15,
        id_oferta=3,
        estado=EstadoViaje.EN_CURSO.value,
        fecha_hora_inicio=datetime(2026, 12, 1, 12, 0, 0),
    )
    monkeypatch.setattr(viaje_service, "obtener_viaje", lambda db, vid: viaje)
    monkeypatch.setattr(
        viaje_service.viaje_repository,
        "actualizar_estado_viaje",
        lambda db, v, campos, commit=False: SimpleNamespace(
            id_viaje=v.id_viaje,
            estado=campos["estado"].value if hasattr(campos["estado"], "value") else campos["estado"],
            fecha_hora_fin=campos["fecha_hora_fin"],
            precio_final=campos["precio_final"],
        ),
    )
    monkeypatch.setattr(
        viaje_service.comision_repository, "obtener_comision_por_viaje", lambda db, vid: None
    )
    monkeypatch.setattr(
        viaje_service.comision_repository, "obtener_configuracion_activa", lambda db: None
    )
    monkeypatch.setattr(
        viaje_service.viaje_repository, "confirmar_transaccion", lambda db, *objs: None
    )

    viaje_act = viaje_service.actualizar_estado_viaje(
        None,
        15,
        ViajeActualizarEstado(
            estado=EstadoViaje.COMPLETADO,
            precio_final=Decimal("10000.00"),
            fecha_hora_fin=datetime(2026, 12, 1, 17, 20, 0, tzinfo=timezone.utc),
        ),
    )
    assert viaje_act.fecha_hora_fin == datetime(2026, 12, 1, 17, 20, 0)
    assert viaje_act.fecha_hora_fin.tzinfo is None


def test_import_wildcard_backend_services():
    """from backend.services import * no debe fallar y debe exportar s3, email y lugar_ia."""
    ns = {}
    exec("from backend.services import *", {}, ns)
    for nombre in (
        "usuario_service",
        "busqueda_service",
        "viaje_service",
        "comision_service",
        "s3_service",
        "email_service",
        "lugar_ia_service",
    ):
        assert nombre in services_pkg.__all__
        assert nombre in ns


def test_validaciones_pydantic_y_constantes_dominio():
    """Valida formato de correo, precisión decimal y constantes RolId / PlataformaSoportada."""
    assert RolId.PASAJERO == 1
    assert RolId.ADMINISTRADOR == 2
    assert PLATAFORMAS_SOPORTADAS == ("uber", "didi", "indrive")
    assert PlataformaSoportada.UBER.value == "uber"

    u = UsuarioCrear(nombre="Pedro Pérez", correo="  pedro@correo.com  ", contrasena="Clave123")
    assert u.correo == "pedro@correo.com"
    assert not hasattr(u, "id_rol")

    with pytest.raises(ValidationError):
        UsuarioBase(nombre="Pedro Pérez", correo="correo-invalido")
    with pytest.raises(ValidationError):
        UsuarioLogin(correo="sin-arroba.com", contrasena="123456")

    with pytest.raises(ValidationError):
        ViajeActualizarEstado(estado=EstadoViaje.COMPLETADO, precio_final=Decimal("123.456"))
    with pytest.raises(ValidationError):
        ConfiguracionComisionCrear(
            porcentaje=Decimal("5.555"),
            fecha_inicio=datetime.now(),
            id_administrador=2,
        )


def test_transaccion_atomica_hace_rollback_si_falla_paso_intermedio(monkeypatch):
    """Verifica rollback ante error intermedio en búsqueda unificada y solicitud de viaje."""
    estado_tx = {"commits": 0, "rollbacks": 0}

    monkeypatch.setattr(
        busqueda_service.usuario_repository,
        "obtener_por_id",
        lambda db, uid: SimpleNamespace(id_usuario=uid),
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "crear_busqueda",
        lambda db, *, origen, destino, id_usuario, estado, commit=False: SimpleNamespace(
            id_busqueda=50, ofertas=[]
        ),
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "listar_plataformas_activas",
        lambda db: [SimpleNamespace(id_plataforma=1, nombre="Uber")],
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "listar_conductores",
        lambda db: [SimpleNamespace(id_conductor=1, calificacion=Decimal("4.8"))],
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "listar_vehiculos",
        lambda db, tipo_vehiculo=None: [SimpleNamespace(id_vehiculo=1, tipo="Economico")],
    )
    monkeypatch.setattr(
        busqueda_service,
        "obtener_distancia_trayecto_cartagena",
        lambda *a, **kw: Decimal("2.50"),
    )

    def boom_oferta(*a, **kw):
        raise RuntimeError("Fallo simulado al insertar oferta")

    monkeypatch.setattr(busqueda_service.busqueda_repository, "crear_oferta", boom_oferta)
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "confirmar_transaccion",
        lambda db, *objs: estado_tx.__setitem__("commits", estado_tx["commits"] + 1),
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "revertir_transaccion",
        lambda db: estado_tx.__setitem__("rollbacks", estado_tx["rollbacks"] + 1),
    )

    with pytest.raises(RuntimeError):
        busqueda_service.ejecutar_busqueda_unificada(
            None, BusquedaCrear(origen="Manga", destino="Centro", id_usuario=1)
        )
    assert estado_tx == {"commits": 0, "rollbacks": 1}

    # También rollback en solicitar_viaje si falla actualizar_estado_oferta
    estado_tx_viaje = {"commits": 0, "rollbacks": 0}
    monkeypatch.setattr(
        viaje_service.busqueda_repository,
        "obtener_oferta_por_id",
        lambda db, oid: SimpleNamespace(id_oferta=oid, estado=EstadoOferta.DISPONIBLE.value),
    )
    monkeypatch.setattr(
        viaje_service.viaje_repository, "obtener_viaje_por_oferta", lambda db, oid: None
    )
    monkeypatch.setattr(
        viaje_service.viaje_repository,
        "crear_viaje",
        lambda db, **kw: SimpleNamespace(id_viaje=88),
    )
    monkeypatch.setattr(
        viaje_service.busqueda_repository,
        "actualizar_estado_oferta",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Fallo actualizando oferta")),
    )
    monkeypatch.setattr(
        viaje_service.viaje_repository,
        "confirmar_transaccion",
        lambda db, *objs: estado_tx_viaje.__setitem__("commits", estado_tx_viaje["commits"] + 1),
    )
    monkeypatch.setattr(
        viaje_service.viaje_repository,
        "revertir_transaccion",
        lambda db: estado_tx_viaje.__setitem__("rollbacks", estado_tx_viaje["rollbacks"] + 1),
    )

    with pytest.raises(RuntimeError):
        viaje_service.solicitar_viaje(None, ViajeCrear(id_oferta=3))
    assert estado_tx_viaje == {"commits": 0, "rollbacks": 1}


def test_busqueda_tipo_vehiculo_eta_y_ranking_multicriterio(monkeypatch):
    """Valida BusquedaCrear.tipo_vehiculo, cálculo Moto/Carro, eta_llegada y ordenamiento unificado."""
    b_default = BusquedaCrear(origen="Manga", destino="Centro", id_usuario=1)
    assert b_default.tipo_vehiculo == TipoVehiculo.CARRO

    b_moto = BusquedaCrear(origen="Manga", destino="Centro", id_usuario=1, tipo_vehiculo="moto")
    assert b_moto.tipo_vehiculo == TipoVehiculo.MOTO

    with pytest.raises(ValidationError):
        BusquedaCrear(origen="Manga", destino="Centro", id_usuario=1, tipo_vehiculo="bicicleta")

    spec = app.openapi()
    assert "tipo_vehiculo" in spec["components"]["schemas"]["BusquedaCrear"]["properties"]
    assert "eta_llegada" in spec["components"]["schemas"]["OfertaRespuesta"]["properties"]

    ofertas_creadas = []
    monkeypatch.setattr(
        busqueda_service.usuario_repository,
        "obtener_por_id",
        lambda db, uid: SimpleNamespace(id_usuario=uid),
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "crear_busqueda",
        lambda db, *, origen, destino, id_usuario, estado, commit=False: SimpleNamespace(
            id_busqueda=77, ofertas=ofertas_creadas
        ),
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "listar_plataformas_activas",
        lambda db: [
            SimpleNamespace(id_plataforma=1, nombre="Uber"),
            SimpleNamespace(id_plataforma=2, nombre="DiDi"),
            SimpleNamespace(id_plataforma=3, nombre="inDrive"),
        ],
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "listar_conductores",
        lambda db: [
            SimpleNamespace(id_conductor=1, nombre="C1", calificacion=Decimal("4.9")),
            SimpleNamespace(id_conductor=2, nombre="C2", calificacion=Decimal("4.8")),
            SimpleNamespace(id_conductor=3, nombre="C3", calificacion=Decimal("4.7")),
        ],
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "listar_vehiculos",
        lambda db, tipo_vehiculo=None: (
            [SimpleNamespace(id_vehiculo=10, tipo="Moto")]
            if tipo_vehiculo == TipoVehiculo.MOTO
            else [SimpleNamespace(id_vehiculo=20, tipo="Economico")]
        ),
    )
    monkeypatch.setattr(
        busqueda_service,
        "obtener_distancia_trayecto_cartagena",
        lambda *a, **kw: Decimal("1.50"),
    )

    plat_map = {
        1: SimpleNamespace(id_plataforma=1, nombre="Uber"),
        2: SimpleNamespace(id_plataforma=2, nombre="DiDi"),
        3: SimpleNamespace(id_plataforma=3, nombre="inDrive"),
    }
    cond_map = {
        1: SimpleNamespace(id_conductor=1, nombre="C1", calificacion=Decimal("4.9")),
        2: SimpleNamespace(id_conductor=2, nombre="C2", calificacion=Decimal("4.8")),
        3: SimpleNamespace(id_conductor=3, nombre="C3", calificacion=Decimal("4.7")),
    }

    def fake_crear_oferta(
        db,
        id_busqueda,
        id_plataforma,
        id_conductor,
        id_vehiculo,
        precio_estimado,
        tiempo_estimado,
        distancia,
        estado,
        commit=False,
    ):
        of = SimpleNamespace(
            id_oferta=len(ofertas_creadas) + 1,
            id_busqueda=id_busqueda,
            id_plataforma=id_plataforma,
            id_conductor=id_conductor,
            id_vehiculo=id_vehiculo,
            precio_estimado=precio_estimado,
            tiempo_estimado=tiempo_estimado,
            distancia=distancia,
            estado=estado.value if hasattr(estado, "value") else estado,
            plataforma=plat_map[id_plataforma],
            conductor=cond_map[id_conductor],
            vehiculo=SimpleNamespace(id_vehiculo=id_vehiculo, tipo="Moto"),
        )
        ofertas_creadas.append(of)
        return of

    monkeypatch.setattr(busqueda_service.busqueda_repository, "crear_oferta", fake_crear_oferta)
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "actualizar_estado_busqueda",
        lambda db, b, est, commit=False: b,
    )
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "confirmar_transaccion",
        lambda db, *objs: None,
    )

    res_moto = busqueda_service.ejecutar_busqueda_unificada(None, b_moto)
    assert len(res_moto.ofertas) == 3
    for of in res_moto.ofertas:
        assert of.id_vehiculo == 10
        assert Decimal("2500") <= of.precio_estimado < Decimal("5500")
        assert 3 <= of.eta_llegada <= 7
    # Con precios similares y 1.5 km, DiDi tiene mejor balance precio/ETA
    assert res_moto.ofertas[0].plataforma.nombre == "DiDi"

    # Ahora CARRO sobre la misma ruta corta: piso mínimo 5500
    ofertas_creadas.clear()
    res_carro = busqueda_service.ejecutar_busqueda_unificada(None, b_default)
    assert len(res_carro.ofertas) == 3
    for of in res_carro.ofertas:
        assert of.id_vehiculo == 20
        assert of.precio_estimado >= Decimal("5500")
        assert 3 <= of.eta_llegada <= 7


def test_seguridad_jwt_rbac_idor_y_bloqueo_escalada(monkeypatch):
    """Valida 401 sin JWT, 403 RBAC/IDOR, registro sin id_rol=2 y toma de identidad desde JWT."""
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-muy-larga-de-32-caracteres-unix")
    app.dependency_overrides[get_db] = lambda: None
    try:
        # 1. Endpoints protegidos sin token -> 401 Unauthorized
        protegidos = [
            ("GET", "/usuarios/", None),
            ("GET", "/usuarios/1", None),
            ("PUT", "/usuarios/1", {"nombre": "Hacker"}),
            ("PATCH", "/usuarios/1/estado", {"estado": "INACTIVO"}),
            ("POST", "/busquedas/", {"origen": "Manga", "destino": "Centro"}),
            ("GET", "/busquedas/1", None),
            ("GET", "/viajes/", None),
            ("GET", "/viajes/usuario/1", None),
            ("POST", "/viajes/solicitar", {"id_oferta": 1}),
            ("PATCH", "/viajes/1/estado", {"estado": "CANCELADO"}),
            ("GET", "/comisiones/", None),
            ("GET", "/comisiones/configuracion/historial", None),
            (
                "POST",
                "/comisiones/configuracion",
                {"porcentaje": "12.00", "fecha_inicio": "2026-12-01T00:00:00"},
            ),
        ]
        for metodo, ruta, cuerpo in protegidos:
            st, _ = _asgi_request(metodo, ruta, cuerpo)
            assert st == 401, f"Se esperaba 401 en {metodo} {ruta}, llegó {st}"

        pasajero1 = SimpleNamespace(
            id_usuario=1,
            nombre="Pasajero Uno",
            correo="p1@correo.com",
            estado=EstadoUsuario.ACTIVO.value,
            id_rol=int(RolId.PASAJERO),
            fecha_registro=datetime(2026, 10, 1, 10, 0, 0),
            telefono="3001112233",
            fecha_nacimiento=None,
            rol=None,
        )
        pasajero2 = SimpleNamespace(
            id_usuario=2,
            nombre="Pasajero Dos",
            correo="p2@correo.com",
            estado=EstadoUsuario.ACTIVO.value,
            id_rol=int(RolId.PASAJERO),
            fecha_registro=datetime(2026, 10, 1, 10, 0, 0),
            telefono=None,
            fecha_nacimiento=None,
            rol=None,
        )
        admin = SimpleNamespace(
            id_usuario=5,
            nombre="Admin UniX",
            correo="admin@unixdriver.co",
            estado=EstadoUsuario.ACTIVO.value,
            id_rol=int(RolId.ADMINISTRADOR),
            fecha_registro=datetime(2026, 10, 1, 10, 0, 0),
            telefono=None,
            fecha_nacimiento=None,
            rol=None,
        )
        usuarios_map = {1: pasajero1, 2: pasajero2, 5: admin}
        monkeypatch.setattr(
            auth_security.usuario_repository,
            "obtener_por_id",
            lambda db, uid: usuarios_map.get(uid),
        )
        monkeypatch.setattr(
            usuario_service.usuario_repository,
            "obtener_por_id",
            lambda db, uid: usuarios_map.get(uid),
        )

        token_p1 = auth_security.crear_access_token(pasajero1)
        token_admin = auth_security.crear_access_token(admin)
        hdr_p1 = {"Authorization": f"Bearer {token_p1}"}
        hdr_admin = {"Authorization": f"Bearer {token_admin}"}

        # 2. Pasajero en rutas Admin -> 403
        for metodo, ruta, cuerpo in [
            ("GET", "/usuarios/", None),
            ("GET", "/viajes/", None),
            ("GET", "/comisiones/", None),
            ("GET", "/comisiones/configuracion/historial", None),
            (
                "POST",
                "/comisiones/configuracion",
                {"porcentaje": "8.00", "fecha_inicio": "2026-12-01T00:00:00"},
            ),
        ]:
            st, _ = _asgi_request(metodo, ruta, cuerpo, hdr_p1)
            assert st == 403, f"Se esperaba 403 para pasajero en {metodo} {ruta}"

        # 3. IDOR: Pasajero #1 intentando ver/editar/desactivar usuario #2 o suspenderse -> 403
        assert _asgi_request("GET", "/usuarios/2", None, hdr_p1)[0] == 403
        assert _asgi_request("PUT", "/usuarios/2", {"nombre": "Otro"}, hdr_p1)[0] == 403
        assert _asgi_request("PATCH", "/usuarios/2/estado", {"estado": "INACTIVO"}, hdr_p1)[0] == 403
        assert _asgi_request("PATCH", "/usuarios/1/estado", {"estado": "SUSPENDIDO"}, hdr_p1)[0] == 403
        assert _asgi_request("GET", "/viajes/usuario/2", None, hdr_p1)[0] == 403

        # Búsqueda / Oferta / Viaje de Pasajero #2 -> 403 para Pasajero #1
        monkeypatch.setattr(
            busqueda_service,
            "obtener_busqueda_por_id",
            lambda db, bid: SimpleNamespace(
                id_busqueda=bid,
                origen="Manga",
                destino="Centro",
                fecha_hora=datetime.now(),
                estado="COMPLETADA",
                id_usuario=2,
                ofertas=[],
            ),
        )
        assert _asgi_request("GET", "/busquedas/99", None, hdr_p1)[0] == 403

        monkeypatch.setattr(
            viaje_service.busqueda_repository,
            "obtener_oferta_por_id",
            lambda db, oid: SimpleNamespace(
                id_oferta=oid,
                estado=EstadoOferta.DISPONIBLE.value,
                busqueda=SimpleNamespace(id_usuario=2),
            ),
        )
        assert _asgi_request("POST", "/viajes/solicitar", {"id_oferta": 10}, hdr_p1)[0] == 403

        viaje_p2 = SimpleNamespace(
            id_viaje=33,
            id_oferta=10,
            estado=EstadoViaje.SOLICITADO.value,
            fecha_hora_inicio=datetime.now(),
            fecha_hora_fin=None,
            precio_final=None,
            oferta=SimpleNamespace(busqueda=SimpleNamespace(id_usuario=2)),
        )
        monkeypatch.setattr(
            viaje_service.viaje_repository,
            "obtener_viaje_por_id",
            lambda db, vid: viaje_p2,
        )
        assert (
            _asgi_request("PATCH", "/viajes/33/estado", {"estado": "CANCELADO"}, hdr_p1)[0]
            == 403
        )

        # 4. Pasajero #1 SÍ puede desactivar su propia cuenta a INACTIVO -> 200
        monkeypatch.setattr(
            usuario_service.usuario_repository,
            "actualizar_estado_usuario",
            lambda db, u, nuevo_est: SimpleNamespace(
                id_usuario=u.id_usuario,
                nombre=u.nombre,
                correo=u.correo,
                telefono=u.telefono,
                fecha_nacimiento=u.fecha_nacimiento,
                fecha_registro=u.fecha_registro,
                estado=nuevo_est.value if hasattr(nuevo_est, "value") else nuevo_est,
                id_rol=u.id_rol,
                rol=None,
            ),
        )
        st_inact, body_inact = _asgi_request(
            "PATCH", "/usuarios/1/estado", {"estado": "INACTIVO"}, hdr_p1
        )
        assert st_inact == 200 and body_inact["estado"] == "INACTIVO"

        # 5. POST /comisiones/configuracion usa id_administrador del JWT aunque body mande otro ID
        capturado_cfg = {}

        def fake_crear_cfg(db, datos):
            capturado_cfg["id_administrador"] = datos.id_administrador
            return SimpleNamespace(
                id_configuracion=12,
                porcentaje=datos.porcentaje,
                fecha_inicio=datos.fecha_inicio,
                fecha_fin=None,
                estado=EstadoConfiguracion.ACTIVA.value,
                id_administrador=datos.id_administrador,
            )

        monkeypatch.setattr(comision_service, "crear_nueva_configuracion", fake_crear_cfg)
        st_cfg, body_cfg = _asgi_request(
            "POST",
            "/comisiones/configuracion",
            {
                "porcentaje": "9.00",
                "fecha_inicio": "2026-12-01T00:00:00",
                "id_administrador": 999,
            },
            hdr_admin,
        )
        assert st_cfg == 201
        assert capturado_cfg["id_administrador"] == 5
        assert body_cfg["id_administrador"] == 5

        # 6. Registro público ignora id_rol=2 -> siempre crea PASAJERO (id_rol=1) y retorna JWT
        monkeypatch.setattr(usuario_service.usuario_repository, "obtener_por_correo", lambda db, c: None)
        monkeypatch.setattr(
            usuario_service.usuario_repository,
            "obtener_rol_por_id",
            lambda db, rid: SimpleNamespace(id_rol=rid, nombre="PASAJERO"),
        )
        monkeypatch.setattr(
            usuario_service.usuario_repository,
            "crear_usuario",
            lambda db, **kw: SimpleNamespace(
                id_usuario=88,
                nombre=kw["nombre"],
                correo=kw["correo"],
                telefono=kw.get("telefono"),
                fecha_nacimiento=kw.get("fecha_nacimiento"),
                fecha_registro=datetime(2026, 12, 1, 10, 0, 0),
                estado=EstadoUsuario.ACTIVO.value,
                id_rol=kw["id_rol"],
                rol=None,
            ),
        )
        st_reg, body_reg = _asgi_request(
            "POST",
            "/usuarios/registro",
            {
                "nombre": "Nuevo Pasajero",
                "correo": "nuevo@correo.com",
                "contrasena": "ClaveSegura123",
                "id_rol": 2,
            },
        )
        assert st_reg == 201
        assert body_reg["id_rol"] == int(RolId.PASAJERO)
        assert body_reg["token_type"] == "bearer"
        assert len(body_reg["access_token"]) > 20
    finally:
        app.dependency_overrides.clear()


def test_bcrypt_rechaza_simulatedhash_y_migra_sha256_legado(monkeypatch):
    """Verifica hashing bcrypt, bloqueo de SimulatedHash/plaintext y migración SHA-256 -> bcrypt."""
    hash_bcrypt = usuario_service._encriptar_contrasena("ClaveSuper123")
    assert hash_bcrypt.startswith("$2b$")
    assert usuario_service._verificar_contrasena("ClaveSuper123", hash_bcrypt) is True
    assert usuario_service._verificar_contrasena("Incorrecta", hash_bcrypt) is False
    assert (
        usuario_service._verificar_contrasena(
            "123456", "$2b$12$KIX/SimulatedHashPasajero1234567890"
        )
        is False
    )
    assert usuario_service._verificar_contrasena("Clave123", "Clave123") is False

    sha256_legado = hashlib.sha256(b"ClaveLegada123").hexdigest()
    usuario_legado = SimpleNamespace(
        id_usuario=21,
        nombre="Usuario Legado",
        correo="legado@correo.com",
        contrasena=sha256_legado,
        estado=EstadoUsuario.ACTIVO.value,
        id_rol=int(RolId.PASAJERO),
    )
    actualizados = []
    monkeypatch.setattr(
        usuario_service.usuario_repository,
        "obtener_por_correo",
        lambda db, correo: usuario_legado if correo == "legado@correo.com" else None,
    )

    def fake_upd_pass(db, uid, nuevo_hash):
        actualizados.append((uid, nuevo_hash))
        usuario_legado.contrasena = nuevo_hash
        return usuario_legado

    monkeypatch.setattr(
        usuario_service.usuario_repository,
        "actualizar_contrasena_usuario",
        fake_upd_pass,
    )

    res = usuario_service.autenticar_usuario(
        None, UsuarioLogin(correo="legado@correo.com", contrasena="ClaveLegada123")
    )
    assert res.id_usuario == 21
    assert len(actualizados) == 1 and actualizados[0][1].startswith("$2b$")


def test_gemini_api_key_en_header_y_cors_restringido(monkeypatch):
    """Verifica que Gemini envíe x-goog-api-key en header (no query string) y CORS no use '*'."""
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeSecretKey12345")
    captura = {}

    class FakeGeminiResp:
        def read(self):
            return json.dumps(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "nombre_oficial": "Torre del Reloj",
                                                "query_mapa": "Torre del Reloj, Cartagena",
                                                "barrio_probable": "Centro",
                                                "categoria": "Monumento",
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                }
            ).encode("utf-8")

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_gemini_urlopen(req, timeout=5):
        captura["url"] = req.full_url
        captura["headers"] = {k.lower(): v for k, v in req.header_items()}
        return FakeGeminiResp()

    monkeypatch.setattr(lugar_ia_service, "urlopen", fake_gemini_urlopen)
    res = lugar_ia_service._interpretar_con_gemini("torre del reloj")
    assert res is not None and res["nombre_oficial"] == "Torre del Reloj"
    assert "key=" not in captura["url"]
    assert captura["headers"].get("x-goog-api-key") == "AIzaFakeSecretKey12345"

    monkeypatch.setenv("CORS_ORIGINS", "*, https://ivans0524.github.io , http://localhost")
    origenes = obtener_cors_origins()
    assert "*" not in origenes
    assert origenes == ["https://ivans0524.github.io", "http://localhost"]


def test_ready_endpoint_retorna_503_si_bd_falla():
    """Valida UD-06: GET /ready retorna HTTP 503 si la consulta de BD falla."""
    from fastapi import HTTPException
    from backend.main import verificar_disponibilidad_bd

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("Conexión caída")

    with pytest.raises(HTTPException) as exc_info:
        verificar_disponibilidad_bd(db=BrokenSession())
    assert exc_info.value.status_code == 503


def test_validacion_contrasena_72_bytes_utf8_registro_y_recuperacion():
    """Valida UD-12: esquemas rechazan contraseñas > 72 bytes UTF-8 (ASCII y multibyte)."""
    from pydantic import ValidationError
    from backend.schemas.usuario import RecuperacionConfirmar, UsuarioCrear

    for clave_invalida in ("B" * 73, "á" * 37, "🚗" * 19):
        with pytest.raises(ValidationError):
            UsuarioCrear(
                nombre="Test Limite",
                correo="limite@correo.com",
                contrasena=clave_invalida,
            )
        with pytest.raises(ValidationError):
            RecuperacionConfirmar(
                correo="limite@correo.com",
                codigo="123456",
                nueva_contrasena=clave_invalida,
            )
