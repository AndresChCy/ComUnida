FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app
COPY scripts/generate_proto.py ./scripts/generate_proto.py

# Genera el código gRPC desde app/proto/suppliers.proto en ESTE entorno: así el
# código generado y el runtime de protobuf instalado son siempre compatibles.
RUN python scripts/generate_proto.py

RUN useradd --system --no-create-home appuser
USER appuser

EXPOSE 8000

# Aplica las migraciones y levanta la API. Para producción conviene mover
# `alembic upgrade head` a un paso de despliegue separado.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
