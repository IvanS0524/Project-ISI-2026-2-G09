# UniX Driver — Backend API & Arquitectura de Servicios

Backend del sistema **UniX Driver**, plataforma de movilidad urbana para **Cartagena de Indias** que centraliza y compara ofertas de transporte de **Uber**, **DiDi** e **inDrive** mediante **proveedores simulados** (sin integraciones comerciales directas con sus APIs privadas), gestionando el ciclo de vida completo desde la búsqueda georreferenciada hasta la solicitud del viaje y la liquidación automática de comisiones.

---

## 1. Visión Arquitectónica

El backend sigue una **Arquitectura en Capas (Layered Architecture)** con separación estricta de responsabilidades sobre **FastAPI**, **SQLAlchemy 2.0 (ORM Declarativo)**, **Pydantic v2** y **JWT (`HS256`) + RBAC**:

```mermaid
flowchart LR
    Client["Clientes (Mobile APK / Web)"] --> Router["Capa de Presentación (routes/)"]
    Router <--> Schema["Contratos DTO (schemas/)"]
    Router --> Service["Capa de Dominio y Negocio (services/)"]
    Service --> Repo["Capa de Persistencia (database/repository/)"]
    Service --> S3["Amazon S3 / JSON Local\n(212 Barrios)"]
    Service --> Geo["Gemini API + Nominatim (OSM)\n(Resolución de Lugares)"]
    Service --> AuthMail["Google OAuth 2.0 & Brevo"]
    Repo --> ORM["Modelos ORM (models/)"]
    ORM --> DB[("PostgreSQL 16 / AWS RDS\n10 Tablas 3FN")]
```

### Responsabilidades por Capa

| Capa | Directorio | Responsabilidad Principal |
| :--- | :--- | :--- |
| **Presentación (Controladores HTTP)** | `backend/routes/` | Definición de endpoints REST, códigos de estado HTTP, inyección de sesión (`Depends(get_db)`) y serialización de respuestas. |
| **Contratos y Validación (DTOs)** | `backend/schemas/` | Validación de entrada/salida con **Pydantic v2** (`ConfigDict(from_attributes=True)`), coordenadas opcionales, restricciones de dominio y `@computed_field`. |
| **Lógica de Negocio (Servicios)** | `backend/services/` | Reglas de negocio, autenticación JWT (`HS256`), hashing `bcrypt`, RBAC, búsqueda binaria $O(\log n)$, cálculo geodésico Haversine (`1.30x`), resolución híbrida de lugares, ranking multicriterio, máquina de estados, limpieza de viajes huérfanos, Google OAuth 2.0, correos Brevo y liquidación de comisiones. |
| **Acceso a Datos (Repositorios)** | `backend/database/repository/` | Consultas transaccionales a PostgreSQL mediante SQLAlchemy 2.0 (`select`, `joinedload`, `selectinload`, `flush`, `commit`), aislando el SQL de la lógica de negocio y de los esquemas Pydantic. |
| **Modelos de Dominio (ORM)** | `backend/models/` | Mapeo Objeto-Relacional de las **10 entidades** del esquema relacional y enumeraciones formales de dominio (`enums.py`). |
| **Infraestructura de Datos** | `backend/database/` | Pool de conexiones SQLAlchemy (`pool_pre_ping`), soporte dual para contraseña estándar (`DATABASE_URL`) o **AWS RDS IAM Authentication Token** con SSL (`USE_RDS_IAM=true`). |

---

## 2. Estructura del Directorio `backend/`

```text
backend/
├── __init__.py
├── main.py                          # Punto de entrada FastAPI, CORS, handlers globales, (/ y /health) y routers
├── Dockerfile                       # Imagen python:3.11-slim con usuario no-root (appuser) y HEALTHCHECK
├── requirements.txt                 # Dependencias de producción (FastAPI, SQLAlchemy, PyJWT, bcrypt, google-auth, etc.)
├── requirements-dev.txt             # Dependencias de desarrollo y pruebas (-r requirements.txt, pytest, httpx)
├── .env.example                     # Plantilla de variables de entorno (BD, AWS, Gemini, OAuth, JWT/CORS, Brevo)
├── data/
│   └── barrios_cartagena.json       # Catálogo oficial de respaldo con los 212 barrios de Cartagena y sus centroides (X, Y)
├── database/
│   ├── __init__.py
│   ├── base.py                      # Clase DeclarativeBase de SQLAlchemy 2.0
│   ├── conexion.py                  # Motor PostgreSQL, get_db() y soporte AWS RDS IAM / SSL
│   ├── README.md                    # Documentación de la capa de acceso a datos SQLAlchemy
│   └── repository/                  # Patrón Repository (acceso a datos desacoplado)
│       ├── usuario_repository.py
│       ├── busqueda_repository.py
│       ├── viaje_repository.py
│       └── comision_repository.py
├── models/                          # Modelos ORM SQLAlchemy 2.0 (10 entidades en 3FN) y Enums
│   ├── enums.py                     # Enumeraciones de dominio (estados, RolId, TipoVehiculo, PlataformaSoportada)
│   ├── usuario.py                   # Rol, Usuario
│   ├── busqueda.py                  # Plataforma, Conductor, Vehiculo, Busqueda, Oferta
│   ├── viaje.py                     # Viaje (vinculado 1:1 con Oferta)
│   └── comision.py                  # ConfiguracionComision, Comision
├── schemas/                         # Esquemas Pydantic v2 (Request / Response DTOs)
│   ├── usuario.py                   # Incluye AuthRespuesta (access_token JWT)
│   ├── busqueda.py                  # Incluye tipo_vehiculo y eta_llegada
│   ├── viaje.py
│   └── comision.py
├── services/                        # Lógica de negocio, seguridad y servicios externos
│   ├── auth_security.py             # Generación/validación JWT (HS256), get_current_user y require_admin (RBAC)
│   ├── usuario_service.py           # Registro (bcrypt), login, Google OAuth 2.0, recuperación anti-enumeración y gestión admin
│   ├── email_service.py             # Envío de códigos de 6 dígitos vía API REST de Brevo
│   ├── busqueda_service.py          # Búsqueda binaria O(log n), Haversine, cotización CARRO/MOTO y ranking 50/35/15
│   ├── lugar_ia_service.py          # Resolución híbrida de lugares (Gemini API header x-goog-api-key + Nominatim OSM + S3)
│   ├── viaje_service.py             # Solicitud, máquina de estados, limpieza de huérfanos y liquidación de comisiones
│   ├── comision_service.py          # Gestión de reglas de comisión, historial y cálculo dinámico sin redundancia
│   └── s3_service.py                # Descarga del catálogo de barrios desde Amazon S3 con fallback local
└── routes/                          # Endpoints REST agrupados por dominio
    ├── usuario_routes.py
    ├── busqueda_routes.py
    ├── viaje_routes.py
    └── comision_routes.py
```

---

## 3. Algoritmos y Reglas de Negocio Clave

### 3.1. Catálogo Híbrido (Amazon S3 + Fallback Local) y Búsqueda Binaria $O(\log n)$
- Al iniciar la consulta de barrios (`busqueda_service.py`), el backend descarga `barrios_cartagena.json` desde **Amazon S3** (`s3_service.py`) y lo mantiene en caché (`@lru_cache`). Si no hay conectividad o credenciales AWS, conmuta automáticamente al respaldo local `backend/data/barrios_cartagena.json`.
- Los **212 barrios oficiales de Cartagena** se normalizan (sin tildes, en mayúsculas) y se pre-ordenan alfabéticamente en memoria para localizar coordenadas mediante **búsqueda binaria pura (`buscar_barrio_binaria`)** en complejidad $O(\log n)$, con respaldo por coincidencia parcial.

### 3.2. Resolución Híbrida de Lugares (`lugar_ia_service.py`)
- El endpoint `GET /busquedas/resolver-lugar?q=...` interpreta sitios turísticos, hoteles, comercios o direcciones dentro de Cartagena de Indias mediante una cascada de tres pasos:
  1. **Interpretación semántica opcional con Gemini API** (si `GEMINI_API_KEY` está configurada), corrigiendo errores ortográficos e identificando nombre oficial, consulta optimizada y barrio probable.
  2. **Geocodificación real en OpenStreetMap (Nominatim)** acotada estrictamente a la caja geográfica de Cartagena ($\text{lat } 10.25\text{–}10.60$, $\text{lon } -75.65\text{ a }-75.35$), asociando el barrio oficial más cercano mediante `encontrar_barrio_mas_cercano`.
  3. **Respaldo con catálogo S3:** si Nominatim no devuelve coincidencias, resuelve las coordenadas oficiales del barrio probable desde el catálogo S3.
- Incorpora caché LRU en memoria de hasta `256` consultas normalizadas.

### 3.3. Cálculo Geodésico de Haversine y Cotización por Coordenadas Exactas
- En `POST /busquedas/`, el esquema `BusquedaCrear` admite opcionalmente `origen_lat`, `origen_lon`, `destino_lat` y `destino_lon` manteniendo **retrocompatibilidad completa** con peticiones basadas únicamente en nombres de barrios.
- A partir de las coordenadas $(\text{latitud}, \text{longitud})$ exactas o de los centroides de los barrios resueltos, `calcular_distancia_haversine_km` calcula la distancia ortodrómica ($R = 6371.0\text{ km}$), aplica un **factor de corrección vial urbano de `1.30x`** (mínimo `1.5 km`, o `1.80 km` dentro del mismo barrio) y genera ofertas sobre las tres plataformas simuladas activas (**Uber**, **DiDi** e **inDrive**).

### 3.4. Ranking Multicriterio de Ofertas y Tipo de Vehículo
- `POST /busquedas/` admite `tipo_vehiculo` (`"CARRO"` por defecto o `"MOTO"`), calculando tarifas realistas por tipo de vehículo y asignando `eta_llegada` (entre `3` y `7` minutos).
- Las ofertas devueltas por `POST /busquedas/` y `GET /busquedas/{id_busqueda}` se ordenan mediante `_adjuntar_eta_y_ordenar_ofertas` aplicando normalización min-max sobre **50 % precio estimado (COP)**, **35 % ETA de llegada (min)** y **15 % calificación del conductor**. El menor puntaje encabeza la lista como opción recomendada.

### 3.5. Seguridad JWT, Contraseñas `bcrypt`, Google OAuth 2.0 y Recuperación vía Brevo
- **Autenticación y RBAC (`auth_security.py`):** `POST /usuarios/login`, `POST /usuarios/registro` y `POST /usuarios/auth/google` retornan `AuthRespuesta` con `access_token` (**JWT HS256**, expiración configurable con `JWT_EXPIRE_MINUTES`). Las rutas protegidas validan identidad, estado `ACTIVO`, rol `ADMINISTRADOR` (`require_admin`) y propiedad del recurso (anti-IDOR).
- **Hashing `bcrypt` con migración transparente:** Las contraseñas nuevas se almacenan con `bcrypt.hashpw`; si una cuenta legada aún conserva SHA-256 hexadecimal en BD, se verifica con `hmac.compare_digest` y se migra automáticamente a `bcrypt` al autenticarse. El registro público fuerza siempre el rol `PASAJERO` (`id_rol = 1`).
- **Google OAuth 2.0:** `POST /usuarios/auth/google` exige `GOOGLE_CLIENT_ID` configurado (`503` si falta) y valida el `id_token` mediante `google.oauth2.id_token.verify_oauth2_token`.
- **Recuperación anti-enumeración:** `POST /usuarios/recuperar/solicitar` y `POST /usuarios/recuperar/confirmar` almacenan códigos de 6 dígitos hasheados con HMAC-SHA256 (15 min de vigencia, *cooldown* de 60 s, protegidos con `threading.Lock`), devolviendo una respuesta genérica `200 OK` al solicitar y enviando el correo vía **Brevo** (`email_service.py`) únicamente si la cuenta existe y está activa.

### 3.6. Máquina de Estados, Limpieza de Huérfanos y Liquidación de Comisiones
- **Solicitud de Viaje (`POST /viajes/solicitar`)**: Valida que la oferta esté disponible, crea el viaje en estado `SOLICITADO` y marca la oferta como `SELECCIONADA`.
- **Limpieza Automática de Viajes Huérfanos en `SOLICITADO`**: Al consultar el historial de un pasajero (`GET /viajes/usuario/{id_usuario}`), `limpiar_viajes_solicitados_huerfanos` detecta viajes que permanecieron en `SOLICITADO` más de `TIMEOUT_VIAJE_SOLICITADO_MIN = 5` minutos y los marca automáticamente como `CANCELADO` con `precio_final = 0.00`.
- **Transiciones Controladas (`PATCH /viajes/{id_viaje}/estado`)**:
  - `SOLICITADO` → `ACEPTADO` | `EN_CURSO` | `COMPLETADO` | `CANCELADO`
  - `ACEPTADO` → `EN_CURSO` | `COMPLETADO` | `CANCELADO`
  - `EN_CURSO` → `COMPLETADO` | `CANCELADO`
  - `COMPLETADO` y `CANCELADO` son estados terminales inmutables (`409 Conflict` ante cualquier intento de transición posterior).
- **Liquidación Automática de Comisión (3FN)**: Cuando un viaje pasa a `COMPLETADO`, se crea de forma idempotente su registro en `comision` vinculado a la regla `ACTIVA` de `configuracion_comision`. El monto monetario se calcula dinámicamente en `ComisionRespuesta` mediante `@computed_field` (`monto_calculado`), evitando redundancia en base de datos.

---

## 4. Referencia de Endpoints de la API REST

| Módulo | Método | Ruta | Acceso | Caso de Uso / Descripción |
| :--- | :---: | :--- | :--- | :--- |
| **Sistema** | `GET` | `/` | Público | Estado operativo del servicio, ciudad y enlace a `/docs`. |
| **Sistema** | `GET` | `/health` | Público | *Healthcheck* (`{"status": "ok", "service": "UniX Driver API"}`) para Docker, CI y app móvil. |
| **Usuarios** | `GET` | `/usuarios/` | Admin (`JWT`) | **DSS02A** — Listar usuarios registrados (filtros opcionales `?id_rol=` y `?estado=`). |
| **Usuarios** | `POST` | `/usuarios/registro` | Público | **DSS01P** — Registrar nuevo usuario (siempre como `PASAJERO`) y emitir JWT. |
| **Usuarios** | `POST` | `/usuarios/login` | Público | **DSS02P / DSS01A** — Autenticar credenciales (`bcrypt`) y retornar perfil + JWT. |
| **Usuarios** | `POST` | `/usuarios/auth/google` | Público | Verificar `id_token` de Google OAuth 2.0, autenticar/registrar pasajero y emitir JWT. |
| **Usuarios** | `POST` | `/usuarios/recuperar/solicitar` | Público | Generar código de 6 dígitos (15 min), enviarlo vía Brevo y responder de forma genérica. |
| **Usuarios** | `POST` | `/usuarios/recuperar/confirmar` | Público | Validar código de 6 dígitos y actualizar contraseña (`bcrypt`) en PostgreSQL. |
| **Usuarios** | `GET` | `/usuarios/{id_usuario}` | Propietario / Admin (`JWT`) | **DSS03P** — Consultar perfil de un usuario por ID. |
| **Usuarios** | `PUT` | `/usuarios/{id_usuario}` | Propietario / Admin (`JWT`) | **DSS03P** — Actualizar nombre, teléfono o fecha de nacimiento. |
| **Usuarios** | `PATCH` | `/usuarios/{id_usuario}/estado` | Propietario (`INACTIVO`) / Admin (`JWT`) | **DSS02A** — Cambiar estado (`ACTIVO`, `INACTIVO`, `SUSPENDIDO`); un pasajero solo puede inactivar su propia cuenta. |
| **Búsquedas** | `GET` | `/busquedas/barrios` | Público | Listar o autocompletar (`?q=`) los 212 barrios oficiales de Cartagena (S3 / JSON local). |
| **Búsquedas** | `GET` | `/busquedas/resolver-lugar` | Público | Resolver lugares y direcciones en Cartagena (`?q=`) usando Gemini API + Nominatim + S3. |
| **Búsquedas** | `POST` | `/busquedas/` | Autenticado (`JWT`) | **DSS04P** — Ejecutar búsqueda unificada (`CARRO`/`MOTO`, barrios o coordenadas) en proveedores simulados con `eta_llegada` y ranking `50/35/15`. |
| **Búsquedas** | `GET` | `/busquedas/{id_busqueda}` | Propietario / Admin (`JWT`) | Consultar una búsqueda y sus ofertas ordenadas por recomendación. |
| **Viajes** | `GET` | `/viajes/` | Admin (`JWT`) | **DSS04A** — Listar todos los viajes del sistema (filtro opcional `?estado=`). |
| **Viajes** | `POST` | `/viajes/solicitar` | Autenticado (`JWT`) | **DSS05P** — Solicitar viaje verificando propiedad de la oferta (`SOLICITADO`). |
| **Viajes** | `GET` | `/viajes/usuario/{id_usuario}` | Propietario / Admin (`JWT`) | **DSS06P** — Consultar historial del pasajero (ejecuta limpieza automática de huérfanos en `SOLICITADO`). |
| **Viajes** | `GET` | `/viajes/{id_viaje}` | Propietario / Admin (`JWT`) | Consultar detalle y estado actual de un viaje. |
| **Viajes** | `PATCH` | `/viajes/{id_viaje}/estado` | Propietario / Admin (`JWT`) | Actualizar estado del viaje (rechaza `409` en estados terminales y genera comisión automática al pasar a `COMPLETADO`). |
| **Comisiones** | `GET` | `/comisiones/configuracion/activa` | Público | Consultar la regla de porcentaje de comisión vigente (`ACTIVA`). |
| **Comisiones** | `GET` | `/comisiones/configuracion/historial` | Admin (`JWT`) | **DSS03A** — Consultar historial completo de configuraciones de comisión. |
| **Comisiones** | `POST` | `/comisiones/configuracion` | Admin (`JWT`) | **DSS03A** — Crear nueva regla de comisión (asigna `id_administrador` desde el JWT y cierra `fecha_fin` de la previa si entra `ACTIVA`). |
| **Comisiones** | `GET` | `/comisiones/` | Admin (`JWT`) | **DSS04A** — Listar comisiones generadas con cálculo dinámico de `monto_calculado` (`0.00` si está `ANULADA`). |

---

## 5. Variables de Entorno (`backend/.env.example`)

Copie `backend/.env.example` como `backend/.env` y complete las credenciales según su entorno (**PostgreSQL Local**, **Docker** o **Amazon RDS + S3**). Nunca suba el archivo `.env` real al repositorio:

```env
# Opción 1: Conexión tradicional con URL directa (Local / Docker / RDS con contraseña)
DATABASE_URL=postgresql+psycopg://postgres:<TU_PASSWORD>@localhost:5432/unixdriver

# Opción 2: Conexión a Amazon RDS PostgreSQL con Autenticación Token IAM
USE_RDS_IAM=false
RDS_HOST=<tu_instancia>.xxxx.us-east-2.rds.amazonaws.com
RDS_PORT=5432
RDS_DB=postgres
RDS_USER=postgres

# Configuración de Amazon S3 (Catálogo de 212 barrios de Cartagena; fallback local si se omite)
AWS_ACCESS_KEY_ID=<tu_access_key_id>
AWS_SECRET_ACCESS_KEY=<tu_secret_access_key>
AWS_REGION=us-east-2
S3_BUCKET_NAME=unixdriver-data-cartagenabarrios-2026
S3_BARRIOS_KEY=barrios_cartagena.json

# API de Gemini para resolución inteligente de lugares en Cartagena (opcional; usa Nominatim + S3 como fallback)
GEMINI_API_KEY=
GEMINI_MODEL=gemini-flash-lite-latest

# Google OAuth 2.0 (verificación de id_token)
GOOGLE_CLIENT_ID=

# Seguridad JWT y CORS
APP_ENV=development
JWT_SECRET_KEY=<clave_secreta_aleatoria_min_32_caracteres>
JWT_EXPIRE_MINUTES=1440
CORS_ORIGINS=http://localhost,https://localhost,capacitor://localhost,http://localhost:5500,http://127.0.0.1:5500,http://localhost:3000,http://127.0.0.1:3000,https://ivans0524.github.io

# Brevo (correo transaccional para códigos de recuperación de contraseña)
BREVO_API_KEY=
BREVO_SENDER_EMAIL=
BREVO_SENDER_NAME=UniX Driver
```

---

## 6. Guía de Ejecución

### Opción 1: Ejecución con Docker Compose (Recomendada)

Inicia **PostgreSQL 16** (aplicando `database/schema.sql` y `database/seed.sql`), el **Backend FastAPI** en el puerto `8000` y el **Frontend Web** en el puerto `3000`:

```powershell
# Desde la raíz del repositorio: construir e iniciar contenedores en segundo plano
docker compose up --build -d

# Consultar logs del backend en tiempo real
docker compose logs -f backend

# Detener los servicios
docker compose down
```

- **Swagger UI (Interactivo)**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`
- **Verificación de estado**: `http://localhost:8000/`

### Opción 2: Ejecución en Entorno Local (Sin Docker)

Requisitos: **Python 3.11+** y **PostgreSQL 15+** con `database/schema.sql` y `database/seed.sql` aplicados.

```powershell
# 1. Crear y activar entorno virtual desde la raíz del repositorio
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias de desarrollo y pruebas
python -m pip install -r backend\requirements-dev.txt

# 3. Configurar variables de entorno
Copy-Item backend\.env.example backend\.env

# 4. Iniciar servidor Uvicorn con recarga en caliente
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 7. Pruebas Automatizadas

La suite de pruebas en [`../tests/`](../tests/README.md) (`test_backend_aws.py`, `test_backend.py`, `test_enums.py` y `test_http_api.py`) valida reglas de dominio, seguridad JWT/RBAC, enumeraciones, flujos HTTP completos con `TestClient` e integración opcional con AWS S3 y Amazon RDS:

```powershell
python -m pytest -v
```
