"""Comunidades de demostración.

Antes vivía en main.py y se ejecutaba al importar la aplicación. Ahora se
invoca desde el arranque solo si SEED_COMMUNITIES=true (ver app/main.py).
"""

from sqlalchemy.orm import Session

from app.modules.communities.models.community import Community


def seed_communities(db: Session):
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
