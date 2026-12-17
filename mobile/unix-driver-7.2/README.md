# UniX Driver · Cartagena — Aplicación Móvil Android (v1.0.0)

Aplicación móvil híbrida para Android (**Capacitor 7 + HTML5/CSS3/ES6**) de **UniX Driver**, integrada con el backend **FastAPI en AWS EC2**, **Amazon RDS (PostgreSQL 16)**, **Amazon S3** y resolución híbrida de lugares (**Gemini API + Nominatim**) para comparar en tiempo real tarifas estimadas de **Uber**, **DiDi** e **inDrive** en Cartagena de Indias.

> **Nota sobre plataformas:** **Uber**, **DiDi** e **inDrive** operan mediante perfiles comparativos estimados dentro de **UniX Driver**; no existen integraciones comerciales directas con sus APIs privadas.

---

## 1. Arquitectura de Integración Mobile → AWS Cloud

```mermaid
flowchart LR
    subgraph MobileApp["App Android (Capacitor 7 · WebView)"]
        UI["Vistas & Controladores (ui.js, boot.js)"]
        Auth["Sesión & Google Sign-In (auth.js)"]
        Admin["Panel Admin (admin.js)"]
        Origen["Origen Dinámico / GPS (origen.js)"]
        Flows["Flujo de Viaje (flows.js)"]
        Dest["Buscador Híbrido (destinos.js)"]
        Mapa["Mapa & Rutas (mapa.js · Leaflet/OSRM)"]
        ApiSvc["Cliente HTTP Central (apiService.js)"]
        Cache["Persistencia Aislada (storage.js / localStorage)"]
    end

    subgraph AWS["Infraestructura AWS & Servicios Externos"]
        EC2["Backend FastAPI (AWS EC2 :8000)"]
        RDS[("Amazon RDS\nPostgreSQL 16")]
        S3[("Amazon S3\n212 Barrios")]
        Geo["Gemini API + Nominatim (OSM)"]
        AuthMail["Google OAuth 2.0 & Brevo"]
    end

    UI --> Auth & Admin & Origen & Flows & Dest
    Flows --> Mapa
    Auth & Admin & Origen & Flows & Dest --> ApiSvc
    ApiSvc <-->|"HTTP/HTTPS JSON REST"| EC2
    Auth -.->|"Credential Manager / GSI"| AuthMail
    UI & Cache -.->|"Caché por id_usuario"| Cache
    EC2 --> RDS
    EC2 --> S3
    EC2 --> Geo
    EC2 --> AuthMail
```

---

## 2. Arquitectura Interna y Funcionalidades Recientes

### 2.1. Cliente HTTP Centralizado, JWT e Inyección Dinámica desde `.env` (`www/js/apiService.js` y `tools/sync-env.js`)
- [`www/js/apiService.js`](www/js/apiService.js) centraliza todas las llamadas REST bajo `window.apiService`, adjunta automáticamente `Authorization: Bearer <token>` (con cierre de sesión limpio ante respuestas `401 Unauthorized`) y prioriza `window.UNIX_API_URL`.
- [`tools/sync-env.js`](tools/sync-env.js) lee `UNIX_API_BASE_URL` y `UNIX_GOOGLE_CLIENT_ID` desde `mobile/unix-driver-7.2/.env` (usando `http://localhost:8000` si no existe `.env`) y regenera `www/config/api-env.js` (archivo autogenerado y excluido en `.gitignore`).
- Control de timeouts mediante `AbortController` (`7000 ms` por defecto, extendido a `10000–12000 ms` en autenticación Google y recuperación por correo).

### 2.2. Autenticación Real: RDS + JWT, Google OAuth 2.0 Nativo/Web y Recuperación vía Brevo (`www/js/auth.js`, `www/js/boot.js`)
- **Correo y contraseña:** `AUTH.registrar` y `AUTH.ingresar` consumen `POST /usuarios/registro` y `POST /usuarios/login`, validando `id_usuario` y `id_rol` desde Amazon RDS y persistiendo el `access_token` JWT en `apiService`. La eliminación/desactivación de cuenta (`#btnDeleteAccount`) invoca `PATCH /usuarios/{id}/estado` con `INACTIVO` antes de limpiar la sesión local.
- **Google Sign-In dual (APK Nativo vs. Web):**
  - En **Android nativo (APK)** (`window.Capacitor.isNativePlatform()`), utiliza el plugin `@capgo/capacitor-social-login` (Credential Manager, configurado en `MainActivity.java`) enviando el `idToken` a `POST /usuarios/auth/google` sin abrir popups ni iframes web.
  - En **navegador Web (PC)**, renderiza el botón oficial de Google Identity Services (`gsi/client`).
- **Recuperación de contraseña:** `AUTH.solicitarCodigo` y `AUTH.cambiarConCodigo` invocan `POST /usuarios/recuperar/solicitar` y `POST /usuarios/recuperar/confirmar` con código de 6 dígitos enviado por correo vía Brevo, propagando los mensajes exactos del backend en la interfaz.

### 2.3. Origen Dinámico sin Valor Fijo Predeterminado (`www/js/origen.js`, `www/js/state.js`, `www/js/flows.js`, `www/js/boot.js`)
- La aplicación **no precarga** un punto fijo por defecto (`origenSugerido: null` en [`www/config/tarifas.js`](www/config/tarifas.js)).
- Al iniciar sesión como pasajero, `ORIGEN_UI.detectarUbicacionInicial()` verifica la geolocalización del dispositivo (`Capacitor.Plugins.Geolocation` o `navigator.geolocation`):
  - **Si el usuario compartió su ubicación:** asigna automáticamente su ubicación actual como origen y resuelve la dirección mediante geocodificación inversa (`MAPA.reversa`).
  - **Si no compartió ubicación:** muestra el placeholder *"Selecciona tu punto de origen"*; al intentar buscar ofertas sin origen definido, muestra aviso y abre automáticamente el selector [`#origenOverlay`](www/index.html) para elegir manualmente o activar GPS.

### 2.4. Buscador Híbrido de Lugares y Coordenadas Exactas (`www/js/destinos.js`, `www/js/origen.js`)
- Carga de inmediato **697 lugares locales verificados** ([`www/data/destinos.json`](www/data/destinos.json)) y sincroniza en segundo plano los **212 barrios oficiales de Cartagena** desde Amazon S3 (`GET /busquedas/barrios`).
- Cuando la búsqueda local no encuentra coincidencias suficientes (desde **3 caracteres**) tras **~500 ms** de pausa, consulta automáticamente `GET /busquedas/resolver-lugar?q=...` (Gemini API + Nominatim + S3) con estado discreto (*"Buscando en Cartagena..."*).
- `FLOW.mostrarOfertas()` envía `origen_lat`, `origen_lon`, `destino_lat`, `destino_lon` y `tipo_vehiculo` (`CARRO` o `MOTO`) en `POST /busquedas/`, calculando la distancia vial en **Leaflet / OSRM** y mostrando ofertas ordenadas con el ranking multicriterio unificado (`50 % precio / 35 % ETA / 15 % calificación`).

### 2.5. Retorno Automático al Viaje Activo, Banner Flotante y Política No-Show (`www/js/ui.js`, `www/js/flows.js`, `www/js/state.js`)
- **`UI.pantallaPorEstadoViaje()` y Banner Flotante (`#activeTripBanner`):** Al navegar a otras pestañas durante un viaje activo (`ASIGNADO`, `EN_CAMINO`, `LLEGO`, `EN_CURSO`, `COMPLETADO`), aparece un banner persistente sobre la barra inferior (`z-index: 1050` con ajuste dinámico para área segura de Android) y el botón *Inicio* retorna directamente a la pantalla del viaje activo.
- **Expiración automática en `SOLICITADO`:** En pantalla `3` (*Conductor asignado*), si transcurren **60 segundos** sin confirmar el viaje, se cancela automáticamente con `precio_final = 0` sin penalización.
- **Tiempo de espera y política *No-Show*:** En pantalla `5` (*Conductor llegó*), cuenta con **45 segundos** de cortesía (alerta visual urgente con `< 15 s`). Si vence el tiempo, aplica cancelación por inasistencia (*No-Show*) con cargo de **`$3.000 COP`**, registra el strike en `unixdriver.sanciones.v1.<id_usuario>` y bloquea nuevas solicitudes durante **5 minutos** al alcanzar **3 strikes**.

### 2.6. Aislamiento Estricto del Historial por Usuario (`www/js/state.js`, `www/js/ui.js`)
- Cada cuenta autenticada almacena su caché bajo la clave aislada `unixdriver.historial.v3.<id_usuario>` (eliminando claves *legacy* compartidas), limpiando memoria y DOM al cerrar sesión y reemplazando estrictamente con lo devuelto por `GET /viajes/usuario/{id_usuario}` en RDS.

### 2.7. Panel de Administrador y *Data Masking* (`www/js/admin.js`)
- Al autenticarse con `id_rol === 2`, se activa `#adminAppView` (`admin-mode`) con 4 pestañas:
  - **Panel:** 4 KPIs en tiempo real, accesos rápidos y lista de viajes recientes.
  - **Usuarios:** Buscador por nombre o correo completo, chips de estado (`Todos`, `Activos`, `Inactivos`, `Suspendidos`), enmascaramiento por defecto de correos y teléfonos bajo **Ley 1581 de 2012 (Habeas Data)** con botón ojo individual por tarjeta, y cambio de estado (`PATCH /usuarios/{id}/estado`).
  - **Comisión:** Tasa vigente, previsualización en vivo, actualización (`POST /comisiones/configuracion`), reactivación rápida desde historial (`GET /comisiones/configuracion/historial`) y listado completo de **Comisiones generadas por viaje** con minimización de datos (sin exponer origen/destino), filtros por plataforma (**Todas**, **Uber**, **DiDi**, **inDrive**) y ordenamiento (`recientes`, `precio_desc`, `precio_asc`).
  - **Reportes:** Resumen operativo, ingresos reales de `state.comisiones` (`monto_calculado`), desempeño por plataforma y Top 5 destinos.

### 2.8. Seguridad de Red en Android (`AndroidManifest.xml` y `network_security_config.xml`)
- [`android/app/src/main/AndroidManifest.xml`](android/app/src/main/AndroidManifest.xml) declara permisos de red/GPS y `android:usesCleartextTraffic="true"`.
- [`android/app/src/main/res/xml/network_security_config.xml`](android/app/src/main/res/xml/network_security_config.xml) permite tráfico HTTP claro hacia el servidor FastAPI en AWS EC2 (`:8000`) evitando bloqueos `ERR_CLEARTEXT_NOT_PERMITTED` en Android 9–15.

---

## 3. Mapeo de Endpoints Consumidos por `apiService.js`

| Flujo / Rol | Método y Ruta Backend | Método en `apiService` | Módulo Consumidor |
| :--- | :--- | :--- | :--- |
| **Registro / Login** | `POST /usuarios/registro` · `POST /usuarios/login` | `registrar()` · `login()` | `auth.js` |
| **Google OAuth 2.0** | `POST /usuarios/auth/google` | `loginConGoogle(idToken)` | `auth.js` |
| **Recuperación (Brevo)** | `POST /usuarios/recuperar/solicitar` · `confirmar` | `solicitarRecuperacion()` · `confirmarRecuperacion()` | `auth.js` |
| **Perfil Usuario** | `GET / PUT /usuarios/{id_usuario}` | `obtenerPerfil()` · `actualizarPerfil()` | `ui.js`, `admin.js` |
| **Barrios S3 (212)** | `GET /busquedas/barrios` | `obtenerBarrios(query)` | `destinos.js` |
| **Buscador Híbrido** | `GET /busquedas/resolver-lugar?q=...` | `resolverLugar(query, signal)` | `destinos.js`, `origen.js` |
| **Cotización Unificada** | `POST /busquedas/` | `buscarOfertas(origen, destino, idUsuario, coords, tipoVehiculo)` | `flows.js` |
| **Solicitud de Viaje** | `POST /viajes/solicitar` | `solicitarViaje(idOferta)` | `flows.js` |
| **Estados & Comisión** | `PATCH /viajes/{id_viaje}/estado` | `actualizarEstadoViaje(id, estado, precio)` | `flows.js` |
| **Historial Pasajero** | `GET /viajes/usuario/{id_usuario}` | `obtenerHistorialViajes(idUsuario)` | `ui.js` |
| **Comisión Activa** | `GET /comisiones/configuracion/activa` | `obtenerComisionActiva()` | `flows.js`, `admin.js` |
| **Admin · Usuarios** | `GET /usuarios/` · `PATCH /usuarios/{id}/estado` | `listarUsuarios()` · `cambiarEstadoUsuario()` | `admin.js` |
| **Admin · Viajes** | `GET /viajes/` | `listarTodosLosViajes()` | `admin.js` |
| **Admin · Comisiones** | `GET /comisiones/` · `GET /comisiones/configuracion/historial` · `POST /comisiones/configuracion` | `listarComisiones()` · `obtenerHistorialConfigComision()` · `crearConfiguracionComision()` | `admin.js` |

---

## 4. Configuración de Entorno (`.env`)

1. Copie `.env.example` como `.env` dentro de `mobile/unix-driver-7.2/` (contiene únicamente las 2 variables que consume la app):
   ```env
   UNIX_API_BASE_URL=http://<EC2_PUBLIC_IP>:8000
   UNIX_GOOGLE_CLIENT_ID=<TU_GOOGLE_WEB_CLIENT_ID>.apps.googleusercontent.com
   ```
2. Ejecute `npm run env:sync` (incluido automáticamente en `npm run build:web` y `npm run sync`) para regenerar `www/config/api-env.js`.
3. Para pruebas puntuales en caliente desde `chrome://inspect`, puede ejecutar:
   ```javascript
   apiService.setBaseUrl('http://<EC2_PUBLIC_IP>:8000');
   ```

---

## 5. Compilación del APK y Pruebas Automatizadas

### Requisitos del Sistema
- **Node.js** `20 LTS` o superior
- **JDK 21** (requerido por Gradle `8.11.1` y el plugin `@capgo/capacitor-social-login`; en [`android/build.gradle`](android/build.gradle) se mantiene alineada la dependencia `androidx.browser:browser:1.8.0` para compatibilidad con `compileSdk 35` y AGP `8.7.2`)
- **Android SDK** (`compileSdk 35` / `targetSdk 35` / `minSdk 23`)

### Comandos desde `mobile/unix-driver-7.2/`

```powershell
# 1. Instalar dependencias de Node y Capacitor
npm install

# 2. Sincronizar variables de .env, regenerar destinos.js y empaquetar UniX-Driver.html
npm run build:web

# 3. Sincronizar activos web y plugins nativos (@capacitor/app, @capgo/capacitor-social-login) en Android
npm run sync

# 4. Ejecutar suite de pruebas unitarias y funcionales (tests/test-v71.mjs y tests/test-boton.mjs)
npm test

# 5. Compilar APK de depuración
cd android
.\gradlew.bat assembleDebug
```

> **Nota sobre JDK en Windows:** Si el sistema tiene otra versión de Java en `PATH` (por ejemplo JDK 17 o JBR 25), indique explícitamente la ruta de su JDK 21 al compilar:
> ```powershell
> .\gradlew.bat assembleDebug "-Dorg.gradle.java.home=<RUTA_A_TU_JDK_21>"
> ```

El APK compilado se genera en:
`mobile/unix-driver-7.2/android/app/build/outputs/apk/debug/app-debug.apk`

---

## 6. Estructura Real del Proyecto

```text
mobile/unix-driver-7.2/
├── www/                                 # Aplicación Web empaquetada por Capacitor
│   ├── index.html                       # Vistas SPA (Login, Buscador, Ofertas, Viaje, Historial, Más, Perfil, Admin)
│   ├── styles.css                       # Estilos base
│   ├── styles-v2.css                    # Ajustes de componentes v2
│   ├── styles-app.css                   # Diseño final móvil 20:9, banner flotante y estilos del Panel Admin
│   ├── config/
│   │   ├── api-env.js                   # Autogenerado desde .env por tools/sync-env.js (ignorado en Git)
│   │   └── tarifas.js                   # Configuración central (tarifas por km, OSRM/OSM y origenSugerido: null)
│   ├── data/
│   │   ├── destinos.json                # Catálogo base de 697 lugares verificados en Cartagena
│   │   └── destinos.js                  # Bundle JS autogenerado por tools/build-destinos.js
│   ├── js/
│   │   ├── storage.js                   # Abstracción de persistencia local
│   │   ├── apiService.js                # Cliente HTTP centralizado hacia FastAPI (AWS EC2)
│   │   ├── auth.js                      # Autenticación RDS, Google OAuth (nativo/web) y recuperación Brevo
│   │   ├── mapa.js                      # Integración Leaflet, OSRM y geocodificación Nominatim
│   │   ├── state.js                     # Máquina de estados, historial aislado por id_usuario y strikes No-Show
│   │   ├── destinos.js                  # Buscador híbrido (local + S3 + resolver-lugar)
│   │   ├── origen.js                    # Selector de origen dinámico, GPS inicial y autocompletado híbrido
│   │   ├── ui.js                        # Navegación, pantallaPorEstadoViaje(), banner flotante y perfil
│   │   ├── flows.js                     # Flujo completo de viaje, timeouts (60s/45s) y política No-Show
│   │   ├── viaje.js                     # Vista de estado activo y último viaje en pestaña Viaje
│   │   ├── admin.js                     # Panel Administrativo (KPIs, Data Masking, comisiones y reportes)
│   │   └── boot.js                      # Arranque DOM, inicialización Google/GPS y botón Atrás nativo
│   ├── img/                             # Logos de Uber, DiDi e inDrive
│   └── vendor/                          # Dependencias empaquetadas locales (Leaflet)
├── android/                             # Proyecto nativo Android (Capacitor 7 + Gradle 8.11.1)
│   ├── build.gradle                     # Configuración global Gradle y alineación androidx.browser:browser:1.8.0
│   ├── keystore.properties.example      # Plantilla para firma de release APK (copiar como android/keystore.properties)
│   └── app/src/main/
│       ├── AndroidManifest.xml          # Permisos de Internet, GPS y usesCleartextTraffic="true"
│       ├── java/com/unixdriver/cartagena/MainActivity.java # Registro nativo SocialLogin (Google)
│       └── res/xml/
│           └── network_security_config.xml # Tráfico HTTP permitido hacia AWS EC2
├── tools/                               # Scripts de construcción e inyección (.env -> api-env.js, destinos.js, HTML único)
│   ├── sync-env.js
│   ├── build-destinos.js
│   └── build-html.js
├── tests/                               # Suite de pruebas automatizadas (Node.js / JSDOM)
│   ├── test-v71.mjs
│   └── test-boton.mjs
├── capacitor.config.json                # Configuración Capacitor 7 y plugins
├── .env.example                         # Plantilla de variables de entorno (UNIX_API_BASE_URL, UNIX_GOOGLE_CLIENT_ID)
└── package.json                         # Dependencias y scripts npm (v1.0.0)
```
