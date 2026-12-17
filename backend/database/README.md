# Capa de Acceso a Datos (`backend/database/`) — UniX Driver

Este paquete implementa la infraestructura de conexión y persistencia sobre **PostgreSQL 16** (local o **Amazon RDS**) utilizando **SQLAlchemy 2.0**.

> Para consultar el script DDL (`schema.sql`), los datos semilla (`seed.sql`) y el detalle del modelo relacional de 10 tablas en 3FN, véase [`../../database/README.md`](../../database/README.md).

---

## Estructura

```text
backend/database/
├── __init__.py
├── base.py                         # Clase DeclarativeBase (Base) compartida por todos los modelos ORM
├── conexion.py                     # Engine PostgreSQL/RDS, SessionLocal, get_db() y token IAM (boto3)
├── README.md                       # Documentación de la capa de acceso a datos
└── repository/                     # Patrón Repository desacoplado de contratos Pydantic
    ├── usuario_repository.py       # Consultas, registro, perfil y actualización de estado de usuarios
    ├── busqueda_repository.py      # Plataformas activas, vehículos por tipo, búsquedas y ofertas
    ├── viaje_repository.py         # Solicitud, historial con carga ansiosa y actualización de estado
    └── comision_repository.py      # Configuraciones vigentes/históricas y liquidación de comisiones
```

---

## Decisiones Técnicas

1. **Soporte dual de conexión (`conexion.py`):**
   - `DATABASE_URL`: conexión directa estándar para entorno local, Docker Compose o pruebas.
   - `USE_RDS_IAM=true`: generación dinámica de tokens IAM de **Amazon RDS** mediante cliente `boto3` reutilizado (con credenciales explícitas o *IAM Instance Profile* en EC2) y conexión SSL (`sslmode=require`).
2. **Transacciones atómicas y desacoplamiento de capas:**
   - Los repositorios reciben parámetros primitivos o diccionarios (sin depender de `backend/schemas/`) y utilizan `db.flush()` en operaciones compuestas para que la capa `services/` confirme una única transacción (`db.commit()`) o revierta (`db.rollback()`) ante errores.
3. **Prevención de consultas N+1:**
   - Los listados administrativos y de historial emplean `joinedload` y `selectinload` sobre las relaciones anidadas (`Viaje` → `Oferta` → `Plataforma` / `Conductor` / `Vehiculo` / `Busqueda` y `Comision` → `Viaje`).
