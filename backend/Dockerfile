# =============================================================================
# Dockerfile - UnixDriver Backend (FastAPI + Python 3.11)
# =============================================================================
FROM python:3.11-slim

# Evitar generación de archivos .pyc, habilitar logs en tiempo real y fijar ruta raíz
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Instalar únicamente curl para HEALTHCHECK (psycopg/bcrypt usan wheels binarios)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system appuser \
    && useradd --system --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser

# Copiar e instalar primero las dependencias de producción (aprovecha caché de capas)
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /app/requirements.txt

# Copiar el código fuente del backend con permisos del usuario no-root
COPY --chown=appuser:appuser backend /app/backend

USER appuser

# Documentar el puerto de la API REST
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

# Ejecutar servidor FastAPI con Uvicorn escuchando conexiones externas
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
