FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY scripts/generate_proto.py ./scripts/generate_proto.py
# Catálogo de demostración: `docker compose exec suppliers python scripts/seed_demo.py`
COPY scripts/seed_demo.py ./scripts/seed_demo.py
COPY app ./app

# Genera suppliers_pb2*.py desde el .proto en ESTE entorno: así el código
# generado y el runtime de protobuf instalado son siempre compatibles.
RUN python scripts/generate_proto.py

RUN useradd --system --no-create-home appuser
USER appuser

# 8000 = REST (privado)  |  50051 = gRPC (red interna entre microservicios)
EXPOSE 8000 50051

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

# Aplica las migraciones y levanta REST + gRPC en el MISMO proceso (el servidor
# gRPC arranca y se detiene con el ciclo de vida de uvicorn). Para producción
# conviene mover `alembic upgrade head` a un paso de despliegue separado.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]