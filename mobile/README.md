# Módulo Mobile — UniX Driver (Cartagena)

Aplicación móvil híbrida para Android del proyecto **UniX Driver**, ubicada en [`unix-driver-7.2/`](unix-driver-7.2/) y conectada en tiempo real con el backend **FastAPI (AWS EC2)**, **Amazon RDS (PostgreSQL 16)** y **Amazon S3**.

---

## 1. Stack Tecnológico

- **Contenedor Nativo:** **Capacitor 7** (`@capacitor/core`, `@capacitor/android`, `@capacitor/app`) con **Android Gradle** (AGP `8.7.2`, `compileSdk 35`, **JDK 21**).
- **Interfaz Web Embebida:** **HTML5 / CSS3 / JavaScript ES6** modular (sin frameworks externos pesados) optimizada para pantallas móviles `20:9`.
- **Mapas y Rutas:** **Leaflet** + **OSRM** / **OpenStreetMap** para trazado vial y cálculo de distancia real por carretera.
- **Autenticación Nativa Google:** **`@capgo/capacitor-social-login`** en Android APK (Credential Manager) y Google Identity Services (`gsi/client`) en navegador web.
- **Pruebas:** **Node.js + JSDOM** (`tests/test-v71.mjs` y `tests/test-boton.mjs`).

---

## 2. Resumen de Vistas y Capacidades

- **Vista Pasajero:**
  - Registro/login contra PostgreSQL (RDS), acceso con **Google OAuth 2.0** y recuperación de contraseña por código de 6 dígitos (vía Brevo).
  - **Origen dinámico:** no establece un origen fijo predeterminado; utiliza automáticamente la ubicación GPS si el pasajero concedió permiso, o solicita selección manual (catálogo local, GPS o búsqueda de dirección).
  - **Buscador híbrido:** 697 lugares locales verificados (incluyendo los 212 barrios oficiales sincronizados con Amazon S3) + autocompletado automático contra `GET /busquedas/resolver-lugar` (Gemini API + Nominatim + S3).
  - Comparación de tarifas en **Moto** o **Carro** sobre proveedores simulados (**Uber**, **DiDi**, **inDrive**), retorno automático al viaje activo mediante banner flotante persistente, expiración automática en `SOLICITADO`, política *No-Show* en `LLEGO` e historial aislado por `id_usuario`.
- **Panel de Administrador:**
  - Enrutamiento exclusivo por rol (`id_rol = 2`), KPIs operativos, gestión de usuarios con enmascaramiento de contacto (*Data Masking* — Ley 1581 de 2012), configuración/reactivación histórica de comisiones, listado completo filtrable/ordenable de comisiones anonimizadas y reportes por plataforma.

---

## 3. Flujo Rápido de Compilación y Pruebas

Desde [`mobile/unix-driver-7.2/`](unix-driver-7.2/):

```powershell
# 0. Configurar entorno (usar http://<EC2_PUBLIC_IP>:8000 o http://localhost:8000)
Copy-Item .env.example .env

# 1. Instalar dependencias e inyectar variables en www/config/api-env.js
npm install
npm run env:sync

# 2. Empaquetar activos web y sincronizar el proyecto Android
npm run build:web
npm run sync

# 3. Ejecutar pruebas automatizadas (JSDOM)
npm test

# 4. Compilar APK de depuración (requiere JDK 21)
cd android
.\gradlew.bat assembleDebug
```

El APK generado queda disponible en `mobile/unix-driver-7.2/android/app/build/outputs/apk/debug/app-debug.apk`.

---

## 4. Documentación Relacionada

- **Guía técnica detallada del módulo móvil:** [`mobile/unix-driver-7.2/README.md`](unix-driver-7.2/README.md)
- **Manual de Usuario (Pasajero y Administrador):** [`docs/iteracion-final/MANUAL_USUARIO.md`](../docs/iteracion-final/MANUAL_USUARIO.md)
