# UniX Driver — Backend API & Arquitectura de Servicios

Backend del sistema **UniX Driver**, plataforma de movilidad urbana para **Cartagena de Indias** que centraliza y compara ofertas de transporte de **Uber**, **DiDi** e **inDrive** mediante **proveedores simulados** (sin integraciones comerciales directas con sus APIs privadas), gestionando el ciclo de vida completo desde la búsqueda georreferenciada hasta la solicitud del viaje y la liquidación automática de comisiones.

---

## 1. Visión Arquitectónica

El backend sigue una **Arquitectura en Capas (Layered Architecture)** con separación estricta de responsabilidades sobre **FastAPI**, **SQLAlchemy 2.0 (ORM Declarativo)** y **Pydantic v2**:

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
| **Lógica de Negocio (Servicios)** | `backend/services/` | Reglas de negocio, búsqueda binaria $O(\log n)$, cálculo geodésico Haversine (`1.30x`), resolución híbrida de lugares, ranking multicriterio, máquina de estados, limpieza de viajes huérfanos, autenticación Google OAuth 2.0, envío de correos Brevo y liquidación de comisiones. |
| **Acceso a Datos (Repositorios)** | `backend/database/repository/` | Consultas transaccionales a PostgreSQL mediante SQLAlchemy 2.0 (`select`, `joinedload`, `flush`, `commit`), aislando el SQL de la lógica de negocio. |
| **Modelos de Dominio (ORM)** | `backend/models/` | Mapeo Objeto-Relacional de las **10 entidades** del esquema relacional con integridad referencial. |
| **Infraestructura de Datos** | `backend/database/` | Pool de conexiones SQLAlchemy (`pool_pre_ping`), soporte dual para contraseña estándar (`DATABASE_URL`) o **AWS RDS IAM Authentication Token** con SSL (`USE_RDS_IAM=true`). |

---

## 2. Estructura del Directorio `backend/`

```text
backend/
├── main.py                          # Punto de entrada FastAPI, CORS, ruta raíz (/) y registro de routers
├── Dockerfile                       # Imagen basada en python:3.11-slim para despliegue en contenedores
├── requirements.txt                 # Dependencias del servidor y suite de pruebas
├── .env.example                     # Plantilla de variables de entorno (Local, Docker, AWS, Gemini, OAuth, Brevo)
├── data/
│   └── barrios_cartagena.json       # Catálogo oficial de respaldo con los 212 barrios de Cartagena y sus centroides (X, Y)
├── database/
│   ├── base.py                      # Clase DeclarativeBase de SQLAlchemy 2.0
│   ├── conexion.py                  # Motor PostgreSQL, get_db() y soporte AWS RDS IAM / SSL
│   ├── README.md                    # Documentación de inicialización de base de datos
│   └── repository/                  # Patrón Repository (acceso a datos desacoplado)
│       ├── usuario_repository.py
│       ├── busqueda_repository.py
│       ├── viaje_repository.py
│       └── comision_repository.py
├── models/                          # Modelos ORM SQLAlchemy 2.0 (10 entidades en 3FN)
│   ├── usuario.py                   # Rol, Usuario
│   ├── busqueda.py                  # Plataforma, Conductor, Vehiculo, Busqueda, Oferta
│   ├── viaje.py                     # Viaje (vinculado 1:1 con Oferta)
│   └── comision.py                  # ConfiguracionComision, Comision
├── schemas/                         # Esquemas Pydantic v2 (Request / Response DTOs)
│   ├── usuario.py
│   ├── busqueda.py
│   ├── viaje.py
│   └── comision.py
├── services/                        # Lógica de negocio y servicios externos
│   ├── usuario_service.py           # Registro, login, Google OAuth 2.0, recuperación y gestión administrativa
│   ├── email_service.py             # Envío de códigos de 6 dígitos vía API REST de Brevo
│   ├── busqueda_service.py          # Búsqueda binaria O(log n), Haversine, cotización multi-app y ranking multicriterio
│   ├── lugar_ia_service.py          # Resolución híbrida de lugares (Gemini API + Nominatim OSM + S3)
│   ├── viaje_service.py             # Solicitud, máquina de estados, limpieza de huérfanos y disparo de comisiones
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

### 3.4. Ranking Multicriterio de Ofertas
- Las ofertas devueltas por `POST /busquedas/` y `GET /busquedas/{id_busqueda}` se ordenan automáticamente mediante `_calcular_puntaje_recomendacion`, ponderando **50% precio estimado (COP)**, **30% tiempo estimado (min)** y **20% calificación del conductor**:
  $$\text{Puntaje} = (\text{Precio} \times 0.50) + (\text{Tiempo} \times 350.0 \times 0.30) - (\text{Calificación} \times 1200.0 \times 0.20)$$
  Donde el menor puntaje encabeza la lista como opción recomendada.

### 3.5. Autenticación con Google OAuth 2.0 y Recuperación por Correo (Brevo)
- `POST /usuarios/auth/google` verifica el `id_token` emitido por Google contra el `GOOGLE_CLIENT_ID` configurado y autentica o registra automáticamente al pasajero en PostgreSQL.
- `POST /usuarios/recuperar/solicitar` y `POST /usuarios/recuperar/confirmar` generan códigos temporales de 6 dígitos (vigencia de 15 minutos) enviados vía **Brevo** (`email_service.py`), sin modificar el esquema SQL de PostgreSQL.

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

| Módulo | Método | Ruta | Caso de Uso / Descripción |
| :--- | :---: | :--- | :--- |
| **Sistema** | `GET` | `/` | Estado operativo del servicio, ciudad y enlace a `/docs`. |
| **Usuarios** | `GET` | `/usuarios/` | **Administrador** — Listar todos los usuarios registrados (filtros opcionales `?id_rol=` y `?estado=`). |
| **Usuarios** | `POST` | `/usuarios/registro` | **DSS01P** — Registrar nuevo usuario (`PASAJERO` o `ADMINISTRADOR`). |
| **Usuarios** | `POST` | `/usuarios/login` | **DSS02P** — Autenticar credenciales y obtener perfil de sesión. |
| **Usuarios** | `POST` | `/usuarios/auth/google` | Autenticar o registrar pasajero verificando `id_token` de Google OAuth 2.0. |
| **Usuarios** | `POST` | `/usuarios/recuperar/solicitar` | Generar código de 6 dígitos (15 min) y enviarlo vía Brevo. |
| **Usuarios** | `POST` | `/usuarios/recuperar/confirmar` | Validar código de 6 dígitos y actualizar contraseña en PostgreSQL. |
| **Usuarios** | `GET` | `/usuarios/{id_usuario}` | **DSS03P** — Consultar perfil de un usuario por ID. |
| **Usuarios** | `PUT` | `/usuarios/{id_usuario}` | **DSS03P** — Actualizar nombre, teléfono o fecha de nacimiento. |
| **Usuarios** | `PATCH` | `/usuarios/{id_usuario}/estado` | **Administrador** — Cambiar estado de cuenta (`ACTIVO`, `INACTIVO`, `SUSPENDIDO`). |
| **Búsquedas** | `GET` | `/busquedas/barrios` | Listar o autocompletar (`?q=`) los 212 barrios oficiales de Cartagena (S3 / JSON local). |
| **Búsquedas** | `GET` | `/busquedas/resolver-lugar` | Resolver lugares y direcciones en Cartagena (`?q=`) usando Gemini API + Nominatim + S3. |
| **Búsquedas** | `POST` | `/busquedas/` | **DSS04P** — Ejecutar búsqueda unificada (por barrios o coordenadas exactas) en proveedores simulados Uber, DiDi e inDrive. |
| **Búsquedas** | `GET` | `/busquedas/{id_busqueda}` | Consultar una búsqueda y sus ofertas ordenadas por recomendación. |
| **Viajes** | `GET` | `/viajes/` | **Administrador** — Listar todos los viajes del sistema (filtro opcional `?estado=`). |
| **Viajes** | `POST` | `/viajes/solicitar` | **DSS05P** — Solicitar viaje seleccionando una oferta disponible (`SOLICITADO`). |
| **Viajes** | `GET` | `/viajes/usuario/{id_usuario}` | **DSS06P** — Consultar historial del pasajero (ejecuta limpieza automática de huérfanos en `SOLICITADO`). |
| **Viajes** | `GET` | `/viajes/{id_viaje}` | Consultar detalle y estado actual de un viaje. |
| **Viajes** | `PATCH` | `/viajes/{id_viaje}/estado` | Actualizar estado del viaje (genera comisión automática al pasar a `COMPLETADO`). |
| **Comisiones** | `GET` | `/comisiones/configuracion/activa` | Consultar la regla de porcentaje de comisión vigente (`ACTIVA`). |
| **Comisiones** | `GET` | `/comisiones/configuracion/historial` | **Administrador** — Consultar historial completo de configuraciones de comisión. |
| **Comisiones** | `POST` | `/comisiones/configuracion` | **DSS01A** — Crear nueva regla de comisión (desactiva la anterior si entra `ACTIVA`). |
| **Comisiones** | `GET` | `/comisiones/` | **DSS02A** — Listar comisiones generadas con cálculo dinámico de `monto_calculado`. |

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

# 2. Instalar dependencias
python -m pip install -r backend\requirements.txt

# 3. Configurar variables de entorno
Copy-Item backend\.env.example backend\.env

# 4. Iniciar servidor Uvicorn con recarga en caliente
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 7. Pruebas Automatizadas

La suite en `tests/test_backend_aws.py` valida la lógica de negocio y la integración opcional con AWS S3 y Amazon RDS mediante `pytest`:

```powershell
python -m pytest -v
```
