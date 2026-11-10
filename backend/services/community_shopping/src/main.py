
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.database.connection import Base, engine, SessionLocal
from src.models.community import Community
from src.api.router import api_router


app = FastAPI(
    title="Community Shopping API",
    description="API para gestionar compras comunitarias",
    version="0.1.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Solo desarrollo
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


Base.metadata.create_all(bind=engine)


def seed_communities():
    db = SessionLocal()

    try:
        if db.query(Community).count() == 0:
            communities = [
                Community(
                    name="Centro de Concepción",
                    description="Comunidad del centro de Concepción",
                    location="Concepción"
                ),
                Community(
                    name="Barrio Universitario",
                    description="Comunidad del sector universitario",
                    location="Concepción"
                ),
                Community(
                    name="Lorenzo Arenas",
                    description="Comunidad de Lorenzo Arenas",
                    location="Concepción"
                ),
                Community(
                    name="San Pedro de la Paz",
                    description="Comunidad de San Pedro de la Paz",
                    location="San Pedro de la Paz"
                )
            ]

            db.add_all(communities)
            db.commit()

    finally:
        db.close()


seed_communities()


@app.get("/")
def root():
    return {"message": "Community Shopping API funcionando"}


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(api_router, prefix="/api/v1")
