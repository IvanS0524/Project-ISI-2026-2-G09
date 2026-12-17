# UniX Driver — Plataforma de Búsqueda Unificada de Transporte (`ISI-2026-2-G09`)

Proyecto de **Ingeniería de Servicios de Internet (Grupo G09 · Periodo 2026-2)** orientado a la movilidad urbana en **Cartagena de Indias, Colombia**.

**UniX Driver** centraliza en una sola aplicación la consulta de trayectos, la comparación multicriterio de tarifas y tiempos estimados, la solicitud y seguimiento de viajes, y la gestión administrativa de usuarios y comisiones sobre tres plataformas de referencia: **Uber**, **DiDi** e **inDrive** (operadas mediante **proveedores simulados** dentro del prototipo académico, sin integraciones comerciales directas con sus APIs privadas).

---

## 1. Arquitectura General

```mermaid
flowchart LR
    Movil["App Móvil Android / Web\n(Capacitor 7 · HTML5/CSS3/ES6 · Leaflet/OSRM)"] -->|"HTTP/HTTPS JSON REST"| EC2["Backend FastAPI (Docker)\nAWS EC2 (:8000)"]
    EC2 -->|"SQLAlchemy 2.0 · SSL / IAM"| RDS[("Amazon RDS\nPostgreSQL 16\n10 Tablas 3FN")]
    EC2 -->|"boto3 + @lru_cache"| S3[("Amazon S3\nCatálogo 212 Barrios\n(+ Fallback JSON Local)")]
    EC2 -->|"Resolución de Lugares"| Geo["Gemini API + Nominatim (OSM)"]
    EC2 -->|"OAuth 2.0 / Correo"| AuthExt["Google OAuth 2.0 & Brevo"]
    EC2 -.->|"Perfiles Tarifarios"| Sim["Proveedores Simulados\nUber · DiDi · inDrive"]
```

### Resumen de Componentes

| Componente | Tecnología Principal | Responsabilidad |
| :--- | :--- | :--- |
| **App Móvil y Web** | **Capacitor 7**, **HTML5 / CSS3 / JavaScript ES6**, **Leaflet + OSRM**, `@capgo/capacitor-social-login` | Vistas de **Pasajero** y **Administrador**, geolocalización GPS, mapas y rutas por carretera, consumo de API REST (`http://<EC2_PUBLIC_IP>:8000`) y pruebas JSDOM. |
| **Backend API REST** | **Python 3.11**, **FastAPI**, **SQLAlchemy 2.0**, **Pydantic v2**, **PyJWT + bcrypt**, **Docker** | Arquitectura en capas, autenticación JWT (`HS256`) y RBAC, búsqueda binaria $O(\log n)$ de barrios, Haversine (`1.30x`), ranking multicriterio unificado, máquina de estados del viaje, liquidación de comisiones y resolución híbrida de lugares. |
| **Base de Datos** | **PostgreSQL 16** (**Amazon RDS** / Docker local) | Esquema normalizado en **3FN** con **10 tablas**, integridad referencial, restricciones `CHECK` y soporte de autenticación estándar o **AWS RDS IAM**. |
| **Cloud e Integraciones** | **Amazon S3**, **Gemini API**, **Nominatim (OSM)**, **Google OAuth 2.0**, **Brevo** | Almacenamiento de los **212 barrios oficiales de Cartagena**, geocodificación inteligente de sitios de interés, inicio de sesión con Google y envío de códigos de recuperación por correo. |

---

## 2. Funcionalidades Principales

### Modo Pasajero
- **Autenticación, JWT y Recuperación:** Registro e inicio de sesión con **bcrypt** y emisión de tokens **JWT (`HS256`)** persistidos en PostgreSQL (Amazon RDS), acceso con **Google OAuth 2.0** (flujo nativo con Credential Manager en Android APK y Google Identity Services en Web) y recuperación de contraseña mediante código de 6 dígitos enviado por correo vía **Brevo**.
- **Origen Dinámico (GPS o Manual):** Si el pasajero otorga permiso de ubicación, la app detecta automáticamente su posición actual con geocodificación inversa; de lo contrario, solicita seleccionar el origen manualmente.
- **Buscador Híbrido de Lugares en Cartagena:** Catálogo local verificado de **697 lugares** (incluidos los **212 barrios oficiales** sincronizados con Amazon S3) + autocompletado automático en segundo plano (`GET /busquedas/resolver-lugar`, desde 3 caracteres) con **Gemini API + Nominatim (OSM) + S3**, enviando coordenadas exactas y `tipo_vehiculo` (`CARRO` / `MOTO`) en `POST /busquedas/`.
- **Comparación y Seguimiento de Viajes:** Cotización diferenciada para **Moto** y **Carro** sobre proveedores simulados (**Uber**, **DiDi**, **inDrive**), visualización de ruta vial con **Leaflet + OSRM**, retorno automático al viaje activo mediante banner flotante persistente (`#activeTripBanner`), cancelación automática de solicitudes sin confirmar (`60 s`), espera en origen (`45 s`) con política *No-Show* y recargo/bloqueo por strikes, e historial aislado por `id_usuario`.

### Modo Administrador
- **Enrutamiento Exclusivo por Rol (`id_rol = 2`):** Acceso directo al Panel Administrativo con 4 pestañas (*Panel*, *Usuarios*, *Comisión*, *Reportes*).
- **KPIs y Reportes Operativos:** Monitoreo de pasajeros activos, viajes finalizados, ingresos por comisión, porcentaje vigente, desempeño por proveedor simulado (**Uber**, **DiDi**, **inDrive**) y Top 5 destinos.
- **Gestión de Usuarios con *Data Masking* (Ley 1581 de 2012 — Habeas Data):** Enmascaramiento por defecto de correos y teléfonos con revelación individual bajo demanda, filtros por estado (`TODOS`, `ACTIVO`, `INACTIVO`, `SUSPENDIDO`) y activación/inactivación en RDS protegida por RBAC (`ADMINISTRADOR`).
- **Gestión de Comisiones:** Configuración y reactivación rápida desde historial de tasas vigentes, junto al listado completo anonimizado de comisiones generadas por viaje filtrable por plataforma y ordenable por fecha o precio.

---

## 3. Estructura del Repositorio

| Ruta | Descripción y Documentación |
| :--- | :--- |
| [`backend/`](backend/README.md) | API REST en FastAPI, arquitectura en capas, autenticación JWT/RBAC, algoritmos de búsqueda/cotización, integración AWS S3/RDS/Gemini/Brevo y Docker. |
| [`database/`](database/README.md) | Scripts SQL puros (`schema.sql` y `seed.sql`) para el esquema relacional de 10 tablas en PostgreSQL. |
| [`mobile/`](mobile/README.md) | Módulo móvil Android con Capacitor 7; guía detallada en [`mobile/unix-driver-7.2/README.md`](mobile/unix-driver-7.2/README.md). |
| [`frontend/`](frontend/README.md) | Sitio web comercial (`index.html` y `faq.html`) con exhibidor interactivo, descarga directa del APK y código QR (desplegado en GitHub Pages y Nginx). |
| [`tests/`](tests/README.md) | Suite de pruebas `pytest` del backend (`test_backend_aws.py`, `test_backend.py`, `test_enums.py`, `test_http_api.py`). |
| [`docs/`](docs/README.md) | Índice maestro de documentación técnica por iteraciones y [Manual de Usuario](docs/iteracion-final/MANUAL_USUARIO.md). |
| [`docker-compose.yml`](docker-compose.yml) | Orquestación de servicios locales (PostgreSQL 16, Backend FastAPI y Frontend Nginx; usa variables de [`.env.example`](.env.example)). |

---

## 4. Guía Rápida de Inicio Local y Pruebas

### 4.1. Levantar Backend y Base de Datos

**Opción A — Docker Compose (Recomendada):**
```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
docker compose up --build -d
```
- Documentación interactiva Swagger UI: `http://localhost:8000/docs`
- Verificación de salud del servicio: `http://localhost:8000/health` (y estado raíz en `http://localhost:8000/`)

**Opción B — Entorno Local Python (sin Docker):**
```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt
Copy-Item backend\.env.example backend\.env
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

### 4.2. Preparar la Aplicación Móvil (`mobile/unix-driver-7.2`)
```powershell
Copy-Item mobile\unix-driver-7.2\.env.example mobile\unix-driver-7.2\.env
npm --prefix mobile/unix-driver-7.2 install
npm --prefix mobile/unix-driver-7.2 run build:web
```
*(Edite `mobile/unix-driver-7.2/.env` con `UNIX_API_BASE_URL=http://<EC2_PUBLIC_IP>:8000` o `http://localhost:8000` antes de empaquetar).*

### 4.3. Ejecutar Suites de Pruebas
```powershell
# Pruebas unitarias, HTTP (TestClient), Enums e integración Cloud del backend (pytest)
python -m pytest -v

# Pruebas funcionales y de interfaz de la aplicación móvil (JSDOM / Node.js: test-v71.mjs y test-boton.mjs)
npm --prefix mobile/unix-driver-7.2 test
```

---

## 5. Equipo de Desarrollo

- **Ivan Andres Sierra Arrieta**
- **Sebastian de Jesus Morales Marimon**
