"""Roles de una membresía.

Vive en un archivo sin dependencias para que modelos, services y public.py
puedan importarlo sin crear ciclos. Otros módulos lo obtienen desde public.py.
"""

from enum import StrEnum


class CommunityRole(StrEnum):
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"
