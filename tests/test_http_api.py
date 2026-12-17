from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401 - asegura registro completo en Base.metadata
from backend.database.base import Base
from backend.database.conexion import get_db
from backend.main import app
from backend.models.busqueda import Conductor, Plataforma, Vehiculo
from backend.models.comision import ConfiguracionComision
from backend.models.enums import (
    EstadoConfiguracion,
    EstadoPlataforma,
    EstadoUsuario,
    RolId,
)
from backend.models.usuario import Rol, Usuario
from backend.services import busqueda_service, usuario_service


@pytest.fixture()
def http_client(monkeypatch):
    """
    Crea una base SQLite en memoria aislada por prueba, siembra datos base
    y expone un `TestClient(app)` conectado vía `dependency_overrides[get_db]`.
    """
    monkeypatch.setenv("JWT_SECRET_KEY", "test-http-secret-key-muy-larga-32-chars")
    monkeypatch.setattr(busqueda_service, "descargar_barrios_desde_s3", lambda: None)
    busqueda_service.cargar_barrios_cartagena.cache_clear()

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as db:
        db.add_all(
            [
                Rol(id_rol=int(RolId.PASAJERO), nombre="PASAJERO"),
                Rol(id_rol=int(RolId.ADMINISTRADOR), nombre="ADMINISTRADOR"),
            ]
        )
        db.flush()

        admin = Usuario(
            nombre="Admin HTTP",
            correo="admin.http@unixdriver.co",
            contrasena=usuario_service._encriptar_contrasena("AdminClave123*"),
            estado=EstadoUsuario.ACTIVO.value,
            id_rol=int(RolId.ADMINISTRADOR),
        )
        db.add(admin)
        db.flush()

        db.add_all(
            [
                Plataforma(nombre="Uber", estado=EstadoPlataforma.ACTIVO.value),
                Plataforma(nombre="DiDi", estado=EstadoPlataforma.ACTIVO.value),
                Plataforma(nombre="inDrive", estado=EstadoPlataforma.ACTIVO.value),
            ]
        )
        db.add_all(
            [
                Conductor(nombre="Rafael Paternina", calificacion=Decimal("4.90"), telefono="3001112233"),
                Conductor(nombre="Edgardo Caraballo", calificacion=Decimal("4.85"), telefono="3004445566"),
                Conductor(nombre="Wilmer Teherán", calificacion=Decimal("4.75"), telefono="3007778899"),
            ]
        )
        db.add_all(
            [
                Vehiculo(placa="CTG-101", marca="Renault", modelo="Logan", tipo="Economico"),
                Vehiculo(placa="CTG-202", marca="Kia", modelo="Picanto", tipo="Confort"),
                Vehiculo(placa="MOT-303", marca="TVS", modelo="Raider", tipo="Moto"),
            ]
        )
        db.add(
            ConfiguracionComision(
                porcentaje=Decimal("10.00"),
                fecha_inicio=datetime(2026, 10, 1, 0, 0, 0),
                estado=EstadoConfiguracion.ACTIVA.value,
                id_administrador=admin.id_usuario,
            )
        )
        db.commit()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        busqueda_service.cargar_barrios_cartagena.cache_clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_http_health_y_raiz(http_client: TestClient):
    """Valida GET / y GET /health sobre TestClient HTTP real."""
    resp_root = http_client.get("/")
    assert resp_root.status_code == 200
    assert resp_root.json()["sistema"] == "UniX Driver API"
    assert resp_root.json()["estado"] == "OPERATIVO"

    resp_health = http_client.get("/health")
    assert resp_health.status_code == 200
    assert resp_health.json() == {"status": "ok", "service": "UniX Driver API"}

    resp_ready = http_client.get("/ready")
    assert resp_ready.status_code == 200
    assert resp_ready.json() == {"status": "ready", "database": "ok"}


def test_http_registro_login_perfil_rbac_e_idor(http_client: TestClient):
    """Valida ciclo HTTP de registro (sin escalada), login JWT, perfil y protección 401/403."""
    # Registro intentando enviar id_rol=2 -> backend fuerza PASAJERO (id_rol=1)
    r_reg1 = http_client.post(
        "/usuarios/registro",
        json={
            "nombre": "Carlos Pasajero",
            "correo": "carlos@correo.com",
            "contrasena": "ClaveSegura123",
            "id_rol": 2,
        },
    )
    assert r_reg1.status_code == 201
    p1 = r_reg1.json()
    assert p1["id_rol"] == int(RolId.PASAJERO)
    assert p1["token_type"] == "bearer"
    assert len(p1["access_token"]) > 20

    # Login con clave incorrecta -> 401
    r_bad = http_client.post(
        "/usuarios/login",
        json={"correo": "carlos@correo.com", "contrasena": "Incorrecta"},
    )
    assert r_bad.status_code == 401

    # Login válido -> emite JWT usable
    r_login = http_client.post(
        "/usuarios/login",
        json={"correo": "carlos@correo.com", "contrasena": "ClaveSegura123"},
    )
    assert r_login.status_code == 200
    token_p1 = r_login.json()["access_token"]
    id_p1 = r_login.json()["id_usuario"]

    # Segundo pasajero para validar IDOR
    r_reg2 = http_client.post(
        "/usuarios/registro",
        json={
            "nombre": "María Pasajera",
            "correo": "maria@correo.com",
            "contrasena": "ClaveSegura123",
        },
    )
    assert r_reg2.status_code == 201
    id_p2 = r_reg2.json()["id_usuario"]

    # Sin token -> 401
    assert http_client.get(f"/usuarios/{id_p1}").status_code == 401
    assert http_client.get("/usuarios/").status_code == 401

    # Acceso autenticado a perfil propio (GET y PUT) -> 200
    r_get = http_client.get(f"/usuarios/{id_p1}", headers=_auth_header(token_p1))
    assert r_get.status_code == 200
    assert r_get.json()["correo"] == "carlos@correo.com"

    r_put = http_client.put(
        f"/usuarios/{id_p1}",
        json={"nombre": "Carlos M. Actualizado", "telefono": "3009998877"},
        headers=_auth_header(token_p1),
    )
    assert r_put.status_code == 200
    assert r_put.json()["nombre"] == "Carlos M. Actualizado"
    assert r_put.json()["telefono"] == "3009998877"

    # IDOR sobre usuario #2 y RBAC en ruta Admin -> 403
    assert http_client.get(f"/usuarios/{id_p2}", headers=_auth_header(token_p1)).status_code == 403
    assert (
        http_client.put(
            f"/usuarios/{id_p2}",
            json={"nombre": "Intruso"},
            headers=_auth_header(token_p1),
        ).status_code
        == 403
    )
    assert http_client.get("/usuarios/", headers=_auth_header(token_p1)).status_code == 403


def test_http_busqueda_carro_moto_viaje_comision_y_admin(http_client: TestClient):
    """Valida flujo HTTP completo: búsqueda CARRO/MOTO, viaje -> COMPLETADO, 409 terminal y Admin."""
    r_p1 = http_client.post(
        "/usuarios/registro",
        json={
            "nombre": "Ana Viajera",
            "correo": "ana.viajera@correo.com",
            "contrasena": "ClaveSegura123",
        },
    )
    assert r_p1.status_code == 201
    token_p1 = r_p1.json()["access_token"]
    id_p1 = r_p1.json()["id_usuario"]

    r_p2 = http_client.post(
        "/usuarios/registro",
        json={
            "nombre": "Pedro Externo",
            "correo": "pedro.ext@correo.com",
            "contrasena": "ClaveSegura123",
        },
    )
    assert r_p2.status_code == 201
    token_p2 = r_p2.json()["access_token"]

    # 1. Búsqueda CARRO y MOTO (sobre ruta real Manga -> Centro en barrios_cartagena.json)
    r_busq_carro = http_client.post(
        "/busquedas/",
        json={
            "origen": "Manga",
            "destino": "Centro",
            "tipo_vehiculo": "CARRO",
            "id_usuario": 999,
        },
        headers=_auth_header(token_p1),
    )
    assert r_busq_carro.status_code == 201
    data_carro = r_busq_carro.json()
    assert data_carro["id_usuario"] == id_p1
    assert data_carro["estado"] == "COMPLETADA"
    assert len(data_carro["ofertas"]) == 3
    for of in data_carro["ofertas"]:
        assert Decimal(str(of["precio_estimado"])) >= Decimal("5500.00")
        assert 3 <= of["eta_llegada"] <= 7
        assert of["vehiculo"]["tipo"] != "Moto"

    r_busq_moto = http_client.post(
        "/busquedas/",
        json={
            "origen": "Manga",
            "destino": "Centro",
            "tipo_vehiculo": "MOTO",
        },
        headers=_auth_header(token_p1),
    )
    assert r_busq_moto.status_code == 201
    data_moto = r_busq_moto.json()
    assert len(data_moto["ofertas"]) == 3
    oferta_elegida = data_moto["ofertas"][0]
    for of in data_moto["ofertas"]:
        assert Decimal("2500.00") <= Decimal(str(of["precio_estimado"])) < Decimal("5500.00")
        assert of["vehiculo"]["tipo"] == "Moto"
        assert 3 <= of["eta_llegada"] <= 7

    # 2. Pasajero #2 no puede solicitar viaje usando oferta de Pasajero #1 -> 403
    r_idor_sol = http_client.post(
        "/viajes/solicitar",
        json={"id_oferta": oferta_elegida["id_oferta"]},
        headers=_auth_header(token_p2),
    )
    assert r_idor_sol.status_code == 403

    # 3. Solicitud legítima y ciclo de vida SOLICITADO -> ACEPTADO -> EN_CURSO -> COMPLETADO
    r_sol = http_client.post(
        "/viajes/solicitar",
        json={"id_oferta": oferta_elegida["id_oferta"]},
        headers=_auth_header(token_p1),
    )
    assert r_sol.status_code == 201
    id_viaje = r_sol.json()["id_viaje"]
    assert r_sol.json()["estado"] == "SOLICITADO"

    assert (
        http_client.patch(
            f"/viajes/{id_viaje}/estado",
            json={"estado": "ACEPTADO"},
            headers=_auth_header(token_p1),
        ).status_code
        == 200
    )
    assert (
        http_client.patch(
            f"/viajes/{id_viaje}/estado",
            json={"estado": "EN_CURSO"},
            headers=_auth_header(token_p1),
        ).status_code
        == 200
    )
    r_comp = http_client.patch(
        f"/viajes/{id_viaje}/estado",
        json={"estado": "COMPLETADO"},
        headers=_auth_header(token_p1),
    )
    assert r_comp.status_code == 200
    assert r_comp.json()["estado"] == "COMPLETADO"

    # Re-mutar viaje terminal -> 409 Conflict
    r_re = http_client.patch(
        f"/viajes/{id_viaje}/estado",
        json={"estado": "CANCELADO"},
        headers=_auth_header(token_p1),
    )
    assert r_re.status_code == 409

    # Historial propio 200 vs ajeno 403
    r_hist = http_client.get(f"/viajes/usuario/{id_p1}", headers=_auth_header(token_p1))
    assert r_hist.status_code == 200 and len(r_hist.json()) == 1
    assert (
        http_client.get(f"/viajes/usuario/{id_p1}", headers=_auth_header(token_p2)).status_code
        == 403
    )

    # 4. Endpoints Admin: Pasajero -> 403, Admin -> 200/201
    for ruta in ("/usuarios/", "/viajes/", "/comisiones/", "/comisiones/configuracion/historial"):
        assert http_client.get(ruta, headers=_auth_header(token_p1)).status_code == 403
    assert (
        http_client.post(
            "/comisiones/configuracion",
            json={
                "porcentaje": "12.50",
                "fecha_inicio": datetime.now(timezone.utc).isoformat(),
            },
            headers=_auth_header(token_p1),
        ).status_code
        == 403
    )

    r_adm_login = http_client.post(
        "/usuarios/login",
        json={"correo": "admin.http@unixdriver.co", "contrasena": "AdminClave123*"},
    )
    assert r_adm_login.status_code == 200
    token_admin = r_adm_login.json()["access_token"]
    id_admin = r_adm_login.json()["id_usuario"]

    assert http_client.get("/usuarios/", headers=_auth_header(token_admin)).status_code == 200
    assert http_client.get("/viajes/", headers=_auth_header(token_admin)).status_code == 200

    r_com = http_client.get("/comisiones/", headers=_auth_header(token_admin))
    assert r_com.status_code == 200
    comisiones = r_com.json()
    assert len(comisiones) == 1
    precio_esp = Decimal(str(oferta_elegida["precio_estimado"]))
    assert Decimal(str(comisiones[0]["monto_calculado"])) == round(
        (precio_esp * Decimal("10.00")) / Decimal("100"), 2
    )

    r_cfg = http_client.post(
        "/comisiones/configuracion",
        json={
            "porcentaje": "12.50",
            "fecha_inicio": datetime.now(timezone.utc).isoformat(),
            "id_administrador": 999,
        },
        headers=_auth_header(token_admin),
    )
    assert r_cfg.status_code == 201
    assert r_cfg.json()["id_administrador"] == id_admin
    assert Decimal(str(r_cfg.json()["porcentaje"])) == Decimal("12.50")


def test_http_liquidacion_servidor_e_historial_comision_inmutable(http_client: TestClient):
    """Valida UD-02 (liquidación controlada en servidor) y UD-03 (comisión histórica inmutable)."""
    r_reg = http_client.post(
        "/usuarios/registro",
        json={
            "nombre": "Laura Financiera",
            "correo": "laura.fin@correo.com",
            "contrasena": "ClaveSegura123",
        },
    )
    assert r_reg.status_code == 201
    id_p = r_reg.json()["id_usuario"]
    token_p = r_reg.json()["access_token"]

    r_adm = http_client.post(
        "/usuarios/login",
        json={"correo": "admin.http@unixdriver.co", "contrasena": "AdminClave123*"},
    )
    assert r_adm.status_code == 200
    token_admin = r_adm.json()["access_token"]

    # Fijar tasa vigente inicial en 5.50%
    assert (
        http_client.post(
            "/comisiones/configuracion",
            json={
                "porcentaje": "5.50",
                "fecha_inicio": datetime.now(timezone.utc).isoformat(),
            },
            headers=_auth_header(token_admin),
        ).status_code
        == 201
    )

    r_busq = http_client.post(
        "/busquedas/",
        json={"origen": "Manga", "destino": "Centro", "tipo_vehiculo": "CARRO"},
        headers=_auth_header(token_p),
    )
    assert r_busq.status_code == 201
    ofertas = r_busq.json()["ofertas"]
    assert len(ofertas) == 3

    # 1) Completar viaje intentando manipular precio_final="1.00" -> el servidor fija precio_estimado
    r_sol1 = http_client.post(
        "/viajes/solicitar",
        json={"id_oferta": ofertas[0]["id_oferta"]},
        headers=_auth_header(token_p),
    )
    assert r_sol1.status_code == 201
    id_v1 = r_sol1.json()["id_viaje"]

    precio_esp1 = Decimal(str(ofertas[0]["precio_estimado"]))
    comision_esp1 = round((precio_esp1 * Decimal("5.50")) / Decimal("100"), 2)

    r_comp1 = http_client.patch(
        f"/viajes/{id_v1}/estado",
        json={"estado": "COMPLETADO", "precio_final": "1.00"},
        headers=_auth_header(token_p),
    )
    assert r_comp1.status_code == 200
    body_comp1 = r_comp1.json()
    assert Decimal(str(body_comp1["precio_final"])) == precio_esp1
    assert Decimal(str(body_comp1["comision_porcentaje"])) == Decimal("5.50")
    assert Decimal(str(body_comp1["comision_monto"])) == comision_esp1
    assert body_comp1["comision_estado"] == "GENERADA"

    # Cambiar tasa activa a 4.40% y comprobar que el viaje antiguo conserva 5.50% en el historial
    assert (
        http_client.post(
            "/comisiones/configuracion",
            json={
                "porcentaje": "4.40",
                "fecha_inicio": datetime.now(timezone.utc).isoformat(),
            },
            headers=_auth_header(token_admin),
        ).status_code
        == 201
    )

    r_hist = http_client.get(f"/viajes/usuario/{id_p}", headers=_auth_header(token_p))
    assert r_hist.status_code == 200
    hist = r_hist.json()
    assert len(hist) == 1
    assert Decimal(str(hist[0]["precio_final"])) == precio_esp1
    assert Decimal(str(hist[0]["comision_porcentaje"])) == Decimal("5.50")
    assert Decimal(str(hist[0]["comision_monto"])) == comision_esp1
    assert hist[0]["comision_estado"] == "GENERADA"

    # 2) Cancelar con es_no_show=True ignorando precio_final manipulado -> 3000.00
    r_sol2 = http_client.post(
        "/viajes/solicitar",
        json={"id_oferta": ofertas[1]["id_oferta"]},
        headers=_auth_header(token_p),
    )
    assert r_sol2.status_code == 201
    id_v2 = r_sol2.json()["id_viaje"]
    r_noshow = http_client.patch(
        f"/viajes/{id_v2}/estado",
        json={"estado": "CANCELADO", "es_no_show": True, "precio_final": "99999.00"},
        headers=_auth_header(token_p),
    )
    assert r_noshow.status_code == 200
    assert Decimal(str(r_noshow.json()["precio_final"])) == Decimal("3000.00")
    assert Decimal(str(r_noshow.json()["comision_monto"])) == Decimal("0.00")

    # 3) Cancelar sin es_no_show ignorando precio_final manipulado -> 0.00
    r_sol3 = http_client.post(
        "/viajes/solicitar",
        json={"id_oferta": ofertas[2]["id_oferta"]},
        headers=_auth_header(token_p),
    )
    assert r_sol3.status_code == 201
    id_v3 = r_sol3.json()["id_viaje"]
    r_cancel = http_client.patch(
        f"/viajes/{id_v3}/estado",
        json={"estado": "CANCELADO", "precio_final": "7500.00"},
        headers=_auth_header(token_p),
    )
    assert r_cancel.status_code == 200
    assert Decimal(str(r_cancel.json()["precio_final"])) == Decimal("0.00")
    assert Decimal(str(r_cancel.json()["comision_monto"])) == Decimal("0.00")


def test_http_rechaza_contrasenas_mayores_72_bytes_utf8(http_client: TestClient):
    """Valida UD-12: rechazo 422 en contraseñas ASCII (>72 chars) y multibyte UTF-8 (>72 bytes)."""
    for idx, clave_larga in enumerate(("A" * 73, "á" * 37, "🔒" * 19)):
        resp = http_client.post(
            "/usuarios/registro",
            json={
                "nombre": f"Usuario Largo {idx}",
                "correo": f"largo{idx}@correo.com",
                "contrasena": clave_larga,
            },
        )
        assert resp.status_code == 422
