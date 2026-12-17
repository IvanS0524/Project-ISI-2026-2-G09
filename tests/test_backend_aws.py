import json
import os
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import text

from backend.database.conexion import engine
from backend.database.repository import usuario_repository
from backend.models.comision import Comision
from backend.models.enums import (
    EstadoBusqueda,
    EstadoComision,
    EstadoPlataforma,
    EstadoUsuario,
    EstadoViaje,
)
from backend.models.usuario import Usuario
from backend.models.viaje import Viaje
from backend.services.busqueda_service import (
    buscar_barrio_binaria,
    calcular_distancia_haversine_km,
    cargar_barrios_cartagena,
    encontrar_barrio_mas_cercano,
    obtener_distancia_trayecto_cartagena,
)
from backend.services import (
    busqueda_service,
    email_service,
    lugar_ia_service,
    usuario_service,
    viaje_service,
)
from backend.services.s3_service import descargar_barrios_desde_s3


# =====================================================================
# 1. PRUEBAS UNITARIAS (Algoritmos, Catálogo de Barrios y Reglas)
# =====================================================================

def test_catalogo_212_barrios_cartagena(monkeypatch):
    """Verifica que el catálogo cargue exactamente los 212 barrios oficiales usando el respaldo local."""
    monkeypatch.setattr(busqueda_service, "descargar_barrios_desde_s3", lambda: None)
    cargar_barrios_cartagena.cache_clear()
    try:
        barrios = cargar_barrios_cartagena()
        assert len(barrios) == 212
    finally:
        cargar_barrios_cartagena.cache_clear()


def test_busqueda_binaria_barrio_existente():
    """Verifica que la búsqueda binaria encuentre 'Pie de la Popa' ignorando mayúsculas/tildes."""
    barrio = buscar_barrio_binaria("Pie de la Popa")
    assert barrio is not None
    assert barrio["nombre_oficial"] == "PIE DE LA POPA"
    assert barrio["coordenada_x"] != 0.0
    assert barrio["coordenada_y"] != 0.0


def test_calculo_distancia_haversine_cartagena():
    """Verifica que la distancia Haversine entre Pie de la Popa y Bocagrande sea coherente (> 1 km)."""
    distancia_km = obtener_distancia_trayecto_cartagena("Pie de la Popa", "Bocagrande")
    assert distancia_km > 1.0
    assert distancia_km < 25.0


def test_distancia_trayecto_con_coordenadas_exactas():
    """Verifica que obtener_distancia_trayecto_cartagena priorice coordenadas exactas sobre búsqueda por nombre."""
    # Torre del Reloj (Centro) -> Hotel Caribe (Bocagrande)
    o_lat, o_lon = 10.4236, -75.5492
    d_lat, d_lon = 10.3987, -75.5579
    dist_exacta = obtener_distancia_trayecto_cartagena(
        "Lugar Libre A",
        "Lugar Libre B",
        origen_lat=o_lat,
        origen_lon=o_lon,
        destino_lat=d_lat,
        destino_lon=d_lon,
    )
    esperada = calcular_distancia_haversine_km(o_lon, o_lat, d_lon, d_lat)
    assert dist_exacta == esperada
    assert Decimal("2.0") < dist_exacta < Decimal("10.0")


def test_encontrar_barrio_mas_cercano_cartagena():
    """Verifica la identificación del barrio oficial más cercano a partir de coordenadas de Cartagena."""
    bocagrande = buscar_barrio_binaria("Bocagrande")
    assert bocagrande is not None
    cercano = encontrar_barrio_mas_cercano(
        float(bocagrande["coordenada_y"]),
        float(bocagrande["coordenada_x"]),
    )
    assert cercano is not None
    assert cercano["nombre_oficial"] == "BOCAGRANDE"

    popa = buscar_barrio_binaria("Pie de la Popa")
    assert popa is not None
    cercano_popa = encontrar_barrio_mas_cercano(
        float(popa["coordenada_y"]),
        float(popa["coordenada_x"]),
    )
    assert cercano_popa is not None
    assert cercano_popa["nombre_oficial"] == "PIE DE LA POPA"


def test_resolver_lugar_cartagena_flujos_y_respaldo(monkeypatch):
    """Valida resolución con Nominatim, respaldo Gemini+S3 y manejo seguro de consultas cortas."""
    lugar_ia_service.limpiar_cache_lugares()
    assert lugar_ia_service.resolver_lugar_cartagena("ab") == []

    # Caso 1: Gemini + Nominatim dentro de la caja geográfica de Cartagena
    monkeypatch.setattr(
        lugar_ia_service,
        "_interpretar_con_gemini",
        lambda q: {
            "nombre_oficial": "Hotel Sofitel Legend Santa Clara",
            "query_mapa": "Hotel Santa Clara, Cartagena, Colombia",
            "barrio_probable": "San Diego",
            "categoria": "Hotel",
        },
    )
    monkeypatch.setattr(
        lugar_ia_service,
        "_consultar_nominatim_cartagena",
        lambda q, limite=3: [
            {
                "name": "Sofitel Legend Santa Clara",
                "display_name": "Sofitel Legend Santa Clara, San Diego, Cartagena, Colombia",
                "lat": "10.4293",
                "lon": "-75.5476",
                "class": "tourism",
                "type": "hotel",
            }
        ],
    )
    res_nom = lugar_ia_service.resolver_lugar_cartagena("hotel santa clara")
    assert len(res_nom) == 1
    assert res_nom[0]["nombre"] == "Hotel Sofitel Legend Santa Clara"
    assert res_nom[0]["fuente"] == "gemini+nominatim"
    assert 10.25 <= res_nom[0]["lat"] <= 10.60
    assert -75.65 <= res_nom[0]["lon"] <= -75.35
    assert res_nom[0]["barrio"]

    # Caso 2: Nominatim vacío -> respaldo Gemini + S3
    lugar_ia_service.limpiar_cache_lugares()
    monkeypatch.setattr(lugar_ia_service, "_consultar_nominatim_cartagena", lambda q, limite=3: [])
    res_s3 = lugar_ia_service.resolver_lugar_cartagena("hotel santa clara")
    assert len(res_s3) == 1
    assert res_s3[0]["fuente"] == "gemini+s3"
    assert res_s3[0]["barrio"].upper() == "SAN DIEGO"
    lugar_ia_service.limpiar_cache_lugares()


def test_tarifas_trayecto_corto_backend_realistas(monkeypatch):
    """Verifica que las tarifas del backend para trayectos cortos (1.5 km) sean proporcionales y menores a $10.000."""
    from types import SimpleNamespace
    from backend.schemas.busqueda import BusquedaCrear
    from backend.services import busqueda_service

    ofertas_creadas = []
    busqueda_fake = SimpleNamespace(
        id_busqueda=1,
        origen="Pie de la Popa",
        destino="Manga",
        estado=EstadoBusqueda.PROCESANDO.value,
        ofertas=[],
    )
    plataformas_fake = [
        SimpleNamespace(id_plataforma=1, nombre="Uber", estado=EstadoPlataforma.ACTIVO.value),
        SimpleNamespace(id_plataforma=2, nombre="DiDi", estado=EstadoPlataforma.ACTIVO.value),
        SimpleNamespace(id_plataforma=3, nombre="inDrive", estado=EstadoPlataforma.ACTIVO.value),
    ]
    conductores_fake = [SimpleNamespace(id_conductor=1, nombre="Carlos", calificacion=Decimal("4.9"))]
    vehiculos_fake = [SimpleNamespace(id_vehiculo=1, marca="Renault", modelo="Logan", placa="CTG-100", tipo="carro")]

    monkeypatch.setattr(busqueda_service.usuario_repository, "obtener_por_id", lambda db, uid: SimpleNamespace(id_usuario=uid))
    monkeypatch.setattr(
        busqueda_service.busqueda_repository,
        "crear_busqueda",
        lambda db, *, origen, destino, id_usuario, estado=EstadoBusqueda.PROCESANDO.value, commit=True: busqueda_fake,
    )
    monkeypatch.setattr(busqueda_service.busqueda_repository, "listar_plataformas_activas", lambda db: plataformas_fake)
    monkeypatch.setattr(busqueda_service.busqueda_repository, "listar_conductores", lambda db: conductores_fake)
    monkeypatch.setattr(busqueda_service.busqueda_repository, "listar_vehiculos", lambda db: vehiculos_fake)
    monkeypatch.setattr(busqueda_service, "obtener_distancia_trayecto_cartagena", lambda *a, **kw: Decimal("1.50"))

    def fake_crear_oferta(db, **kwargs):
        of = SimpleNamespace(
            precio_estimado=kwargs["precio_estimado"],
            tiempo_estimado=kwargs["tiempo_estimado"],
            conductor=conductores_fake[0],
        )
        ofertas_creadas.append(of)
        busqueda_fake.ofertas.append(of)
        return of

    monkeypatch.setattr(busqueda_service.busqueda_repository, "crear_oferta", fake_crear_oferta)
    monkeypatch.setattr(busqueda_service.busqueda_repository, "actualizar_estado_busqueda", lambda db, b, est, commit=True: b)

    res = busqueda_service.ejecutar_busqueda_unificada(None, BusquedaCrear(origen="Pie de la Popa", destino="Manga", id_usuario=1))
    precios = [float(o.precio_estimado) for o in res.ofertas]
    assert len(precios) == 3
    assert all(5500 <= pr <= 7000 for pr in precios)


def test_calculo_dinamico_comision_sin_redundancia():
    """Verifica la regla de negocio: calcular el monto de comisión dinámicamente sin guardarlo en BD."""
    comision = Comision(porcentaje_aplicado=Decimal("5.50"), estado=EstadoComision.GENERADA.value)
    monto = comision.calcular_comision(Decimal("15500.00"))
    assert monto == Decimal("852.50")


def test_limpiar_viajes_solicitados_huerfanos():
    """Verifica que viajes en SOLICITADO > 5 min se cancelen automáticamente sin alterar los recientes o completados."""
    class DummyDB:
        def __init__(self):
            self.commits = 0
            self.refreshes = []

        def commit(self):
            self.commits += 1

        def refresh(self, obj):
            self.refreshes.append(obj.id_viaje)

    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    v_huerfano = Viaje(
        id_viaje=10,
        id_oferta=1,
        estado=EstadoViaje.SOLICITADO.value,
        fecha_hora_inicio=ahora - timedelta(minutes=7),
    )
    v_reciente = Viaje(
        id_viaje=11,
        id_oferta=2,
        estado=EstadoViaje.SOLICITADO.value,
        fecha_hora_inicio=ahora - timedelta(minutes=2),
    )
    v_completado = Viaje(
        id_viaje=12,
        id_oferta=3,
        estado=EstadoViaje.COMPLETADO.value,
        precio_final=Decimal("14000.00"),
        fecha_hora_inicio=ahora - timedelta(minutes=30),
        fecha_hora_fin=ahora - timedelta(minutes=15),
    )

    db = DummyDB()
    resultado = viaje_service.limpiar_viajes_solicitados_huerfanos(
        db, [v_huerfano, v_reciente, v_completado]
    )

    assert len(resultado) == 3
    assert v_huerfano.estado == EstadoViaje.CANCELADO.value
    assert v_huerfano.precio_final == Decimal("0.00")
    assert v_huerfano.fecha_hora_fin is not None
    assert v_reciente.estado == EstadoViaje.SOLICITADO.value
    assert v_reciente.fecha_hora_fin is None
    assert v_completado.estado == EstadoViaje.COMPLETADO.value
    assert db.commits == 1
    assert db.refreshes == [10]


def test_recuperacion_contrasena_exito_incorrecto_y_expirado(monkeypatch):
    """Valida recuperación segura (anti-enumeración, cooldown, HMAC, bcrypt y expiración)."""
    with usuario_service._CODIGOS_LOCK:
        usuario_service._CODIGOS_RECUPERACION.clear()
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib-test-fake-key")
    monkeypatch.setenv("BREVO_SENDER_EMAIL", "no-reply@unixdriver.com")
    monkeypatch.setenv("BREVO_SENDER_NAME", "UniX Driver")

    usuario_fake = Usuario(
        id_usuario=42,
        nombre="Ana Torres",
        correo="ana@correo.com",
        contrasena=usuario_service._encriptar_contrasena("anterior123"),
        estado=EstadoUsuario.ACTIVO.value,
        id_rol=1,
    )
    peticiones_brevo = []
    hashes_guardados = []

    class FakeHttpResponse:
        def __init__(self, status_code=201, body=b'{"messageId":"<msg-1>"}'):
            self.status = status_code
            self._body = body

        def read(self):
            return self._body

        def getcode(self):
            return self.status

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_brevo_urlopen(req, timeout=10):
        peticiones_brevo.append(
            {
                "url": req.full_url,
                "headers": dict(req.header_items()),
                "body": json.loads(req.data.decode("utf-8")),
            }
        )
        return FakeHttpResponse(201)

    monkeypatch.setattr(email_service, "urlopen", fake_brevo_urlopen)
    monkeypatch.setattr(
        usuario_repository,
        "obtener_por_correo",
        lambda db, correo: usuario_fake if correo == "ana@correo.com" else None,
    )

    def fake_actualizar_pass(db, id_usuario, nuevo_hash):
        hashes_guardados.append((id_usuario, nuevo_hash))
        usuario_fake.contrasena = nuevo_hash
        return usuario_fake

    monkeypatch.setattr(
        usuario_repository,
        "actualizar_contrasena_usuario",
        fake_actualizar_pass,
    )

    # 0. Correo no registrado -> 200 OK genérico (anti-enumeración) sin enviar correo Brevo
    resp_inex = usuario_service.solicitar_recuperacion_contrasena(
        None, "inexistente@correo.com"
    )
    assert resp_inex["ok"] is True
    assert resp_inex["mensaje"] == usuario_service.MENSAJE_RECUPERACION_GENERICO
    assert len(peticiones_brevo) == 0

    # 1. Solicitud exitosa -> llama a Brevo y guarda código hasheado (nunca en texto plano)
    resp_sol = usuario_service.solicitar_recuperacion_contrasena(None, "ANA@CORREO.COM")
    assert resp_sol["ok"] is True
    assert resp_sol["mensaje"] == usuario_service.MENSAJE_RECUPERACION_GENERICO
    assert len(peticiones_brevo) == 1
    assert peticiones_brevo[0]["url"] == email_service.BREVO_SMTP_EMAIL_URL
    assert peticiones_brevo[0]["headers"].get("Api-key") == "xkeysib-test-fake-key"

    import re as _re
    match_otp = _re.search(r">(\d{6})<", peticiones_brevo[0]["body"]["htmlContent"])
    assert match_otp is not None
    codigo_real = match_otp.group(1)

    with usuario_service._CODIGOS_LOCK:
        registro = usuario_service._CODIGOS_RECUPERACION["ana@correo.com"]
        assert "codigo" not in registro
        assert registro["codigo_hash"] and registro["codigo_hash"] != codigo_real

    # Cooldown de 60s impide reenvío inmediato -> 429
    with pytest.raises(HTTPException) as exc_cd:
        usuario_service.solicitar_recuperacion_contrasena(None, "ana@correo.com")
    assert exc_cd.value.status_code == 429

    # 2. Código incorrecto -> 400 e incrementa intentos
    codigo_malo = "000000" if codigo_real != "000000" else "999999"
    with pytest.raises(HTTPException) as exc_bad:
        usuario_service.confirmar_recuperacion_contrasena(
            None, "ana@correo.com", codigo_malo, "NuevaClave123"
        )
    assert exc_bad.value.status_code == 400
    assert usuario_service._CODIGOS_RECUPERACION["ana@correo.com"]["intentos"] == 1

    # 3. Código correcto -> actualiza contraseña en bcrypt y limpia memoria
    resp_ok = usuario_service.confirmar_recuperacion_contrasena(
        None, "ana@correo.com", codigo_real, "NuevaClave123"
    )
    assert resp_ok["ok"] is True
    assert "ana@correo.com" not in usuario_service._CODIGOS_RECUPERACION
    assert len(hashes_guardados) == 1
    assert hashes_guardados[0][0] == 42
    assert hashes_guardados[0][1].startswith("$2b$")
    assert usuario_service._verificar_contrasena("NuevaClave123", hashes_guardados[0][1])

    # 4. Código expirado -> 400 y elimina registro vencido
    with usuario_service._CODIGOS_LOCK:
        usuario_service._CODIGOS_RECUPERACION["ana@correo.com"] = {
            "codigo_hash": usuario_service._hash_codigo_recuperacion("ana@correo.com", "654321"),
            "expira_en": time.time() - 5,
            "solicitado_en": time.time() - 120,
            "intentos": 0,
            "id_usuario": 42,
        }
    with pytest.raises(HTTPException) as exc_exp:
        usuario_service.confirmar_recuperacion_contrasena(
            None, "ana@correo.com", "654321", "OtraClave123"
        )
    assert exc_exp.value.status_code == 400
    assert "expirado" in exc_exp.value.detail.lower() or "activa" in exc_exp.value.detail.lower()
    assert "ana@correo.com" not in usuario_service._CODIGOS_RECUPERACION

    # 5. Brevo sin configurar -> 503 sin dejar código guardado
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    with pytest.raises(HTTPException) as exc_503:
        usuario_service.solicitar_recuperacion_contrasena(None, "ana@correo.com")
    assert exc_503.value.status_code == 503
    assert "ana@correo.com" not in usuario_service._CODIGOS_RECUPERACION


def test_autenticar_con_google_nuevo_existente_y_errores(monkeypatch):
    """Valida Google OAuth 2.0 con google-auth (registro, existente, inactivo, aud, email y CLIENT_ID vacío)."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-unix-test.apps.googleusercontent.com")
    almacen = {}
    siguiente_id = {"n": 100}
    token_payload_actual = {}

    def fake_verify_oauth2_token(token, request, audience=None):
        return dict(token_payload_actual)

    monkeypatch.setattr(
        usuario_service.google_id_token,
        "verify_oauth2_token",
        fake_verify_oauth2_token,
    )
    monkeypatch.setattr(
        usuario_repository,
        "obtener_por_correo",
        lambda db, correo: almacen.get(correo),
    )

    def fake_crear_usuario(
        db,
        *,
        nombre,
        correo,
        contrasena_hash,
        id_rol,
        telefono=None,
        fecha_nacimiento=None,
        commit=True,
    ):
        u = Usuario(
            id_usuario=siguiente_id["n"],
            nombre=nombre,
            correo=correo,
            contrasena=contrasena_hash,
            telefono=telefono,
            fecha_nacimiento=fecha_nacimiento,
            estado=EstadoUsuario.ACTIVO.value,
            id_rol=id_rol,
        )
        siguiente_id["n"] += 1
        almacen[correo] = u
        return u

    monkeypatch.setattr(usuario_repository, "crear_usuario", fake_crear_usuario)

    # 1. Usuario nuevo -> se registra automáticamente con id_rol=1, estado ACTIVO y hash bcrypt
    token_payload_actual.clear()
    token_payload_actual.update(
        {
            "iss": "https://accounts.google.com",
            "email": "Laura.Gomez@gmail.com",
            "email_verified": True,
            "name": "Laura Gómez",
            "aud": "client-unix-test.apps.googleusercontent.com",
        }
    )
    u_nuevo = usuario_service.autenticar_con_google(None, "x" * 32)
    assert u_nuevo.id_usuario == 100
    assert u_nuevo.correo == "laura.gomez@gmail.com"
    assert u_nuevo.nombre == "Laura Gómez"
    assert u_nuevo.id_rol == 1
    assert u_nuevo.estado == EstadoUsuario.ACTIVO.value
    assert u_nuevo.telefono is None
    assert u_nuevo.contrasena.startswith("$2b$")

    # 2. Usuario ya existente ACTIVO -> retorna el mismo sin duplicarlo
    u_rep = usuario_service.autenticar_con_google(None, "x" * 32)
    assert u_rep.id_usuario == 100
    assert len(almacen) == 1

    # 3. Usuario existente INACTIVO -> 403
    u_rep.estado = EstadoUsuario.INACTIVO.value
    with pytest.raises(HTTPException) as exc_inactivo:
        usuario_service.autenticar_con_google(None, "x" * 32)
    assert exc_inactivo.value.status_code == 403

    # 4. aud distinto al GOOGLE_CLIENT_ID -> 401
    token_payload_actual["aud"] = "otro-client-id.apps.googleusercontent.com"
    with pytest.raises(HTTPException) as exc_aud:
        usuario_service.autenticar_con_google(None, "x" * 32)
    assert exc_aud.value.status_code == 401

    # 5. email_verified != true -> 401
    token_payload_actual["aud"] = "client-unix-test.apps.googleusercontent.com"
    token_payload_actual["email_verified"] = False
    with pytest.raises(HTTPException) as exc_unverified:
        usuario_service.autenticar_con_google(None, "x" * 32)
    assert exc_unverified.value.status_code == 401

    # 6. GOOGLE_CLIENT_ID vacío -> 503 obligatorio
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    with pytest.raises(HTTPException) as exc_no_cfg:
        usuario_service.autenticar_con_google(None, "x" * 32)
    assert exc_no_cfg.value.status_code == 503


# =====================================================================
# 2. PRUEBAS DE INTEGRACIÓN CON AWS (S3 y RDS PostgreSQL)
# =====================================================================

@pytest.mark.skipif(
    not os.getenv("AWS_ACCESS_KEY_ID"),
    reason="Credenciales de AWS no configuradas en el entorno actual",
)
def test_integracion_aws_s3_barrios():
    """Comprueba la descarga directa del JSON de barrios desde el bucket de Amazon S3."""
    datos_s3 = descargar_barrios_desde_s3()
    assert datos_s3 is not None
    assert len(datos_s3) == 212


@pytest.mark.skipif(
    not os.getenv("DATABASE_URL") and os.getenv("USE_RDS_IAM", "false").lower() != "true",
    reason="Conexión a base de datos no configurada en backend/.env",
)
def test_integracion_aws_rds_postgresql():
    """Comprueba la conexión real a PostgreSQL (Amazon RDS) y verifica los datos semilla."""
    with engine.connect() as conn:
        total_usuarios = conn.execute(text("SELECT COUNT(*) FROM usuario")).scalar()
        total_plataformas = conn.execute(text("SELECT COUNT(*) FROM plataforma")).scalar()

        assert total_usuarios >= 5
        assert total_plataformas == 3