# Pruebas Automatizadas - UniX Driver

Esta carpeta contiene la suite de pruebas automatizadas del backend de **UniX Driver**, desarrollada con **pytest** para validar reglas de negocio, enumeraciones de dominio, seguridad JWT/RBAC, flujos HTTP reales con `TestClient` e integración opcional con **AWS** (Amazon S3 y Amazon RDS).

---

## Estructura del Directorio

```text
tests/
├── test_backend_aws.py   # Pruebas unitarias de negocio/lugares/AWS S3-RDS y recuperación (13 pruebas)
├── test_backend.py       # Pruebas de seguridad JWT/bcrypt/Google OAuth/CORS, fechas UTC y estados (18 pruebas)
├── test_enums.py         # Validación de los 9 Enum de dominio y esquemas Pydantic (6 pruebas)
├── test_http_api.py      # Pruebas HTTP E2E con FastAPI TestClient sobre SQLite en memoria (3 pruebas)
└── README.md             # Documentación y guía de ejecución de pruebas
```

> **Nota sobre pruebas del cliente móvil:** Las pruebas automatizadas de la interfaz móvil (Node.js / JSDOM) se encuentran en `mobile/unix-driver-7.2/tests/` (`test-v71.mjs` con 73 aserciones y `test-boton.mjs` con 95 aserciones = **168 aserciones**) y se ejecutan con `npm test` dentro de esa carpeta.

---

## Cobertura de la Suite Backend (40 pruebas en total)

1. **`test_backend_aws.py` (13 pruebas):**
   - Catálogo oficial de **212 barrios de Cartagena** (usando *fallback* local aislado y prueba opcional contra S3), búsqueda binaria $O(\log n)$ y resolución híbrida de lugares.
   - Cálculo geodésico Haversine (`1.30x`), ranking multicriterio, cálculo dinámico de comisiones en 3FN y recuperación de contraseña vía Brevo.
   - Pruebas opcionales de integración Cloud (**Amazon S3** y **Amazon RDS**) con `@pytest.mark.skipif` cuando no hay credenciales configuradas.
2. **`test_backend.py` (18 pruebas):**
   - `GET /health`, comparación de fechas UTC *naive* vs *aware*, inmutabilidad de viajes terminales (`409 Conflict`) y `monto_calculado = 0.00` en comisiones `ANULADA`.
   - Emisión y validación de JWT (`HS256`), hashing `bcrypt`, rechazo del antiguo hash simulado, migración transparente desde SHA-256, registro sin escalada de rol, Google OAuth 2.0 estricto y respuestas genéricas anti-enumeración en recuperación.
3. **`test_enums.py` (6 pruebas):**
   - Consistencia de los **9 Enum de dominio** (`EstadoUsuario`, `EstadoPlataforma`, `EstadoBusqueda`, `EstadoOferta`, `EstadoViaje`, `EstadoConfiguracion`, `EstadoComision`, `RolId` y `TipoVehiculo`) con esquemas Pydantic v2.
4. **`test_http_api.py` (3 pruebas HTTP reales con `TestClient`):**
   - Ciclo completo de registro, login JWT, acceso autenticado, bloqueo `401`/`403` (RBAC e IDOR), búsquedas `CARRO`/`MOTO`, ciclo de viaje hasta `COMPLETADO` con comisión y endpoints administrativos.

---

## Guía de Ejecución

### 1. Requisitos previos
Desde la raíz del repositorio, instala las dependencias de desarrollo y pruebas (incluye `pytest` y `httpx`):

```powershell
python -m pip install -r backend/requirements-dev.txt
```

### 2. Ejecutar toda la suite del backend

**En Windows (PowerShell):**
*(Se recomienda usar `python -m` para evitar errores de PATH en Windows)*
```powershell
python -m pytest -v
```

**En Linux / macOS:**
```bash
pytest -v
```

### 3. Ejecutar un archivo específico
```powershell
python -m pytest tests/test_http_api.py -v
```

### 4. Resultados esperados
- **Con `backend/.env` configurado (credenciales de AWS activas):** Las **40 pruebas** pasan en verde (`40 passed`).
- **Sin credenciales de AWS (entorno local limpio o CI):** Las **38 pruebas locales/HTTP** pasan en verde y las 2 pruebas de integración Cloud (S3 y RDS) se reportan como omitidas (`2 skipped`) de forma controlada.

---

## Pruebas del Cliente Móvil

Para validar la interfaz móvil, autenticación JWT del cliente y empaquetado desde la raíz del repositorio:

```powershell
npm --prefix mobile/unix-driver-7.2 test
```
