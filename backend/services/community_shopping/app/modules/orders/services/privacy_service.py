"""Supresión de datos personales en Orders (Ley 21.719).

Orders no guarda nombre, correo ni RUT: solo el UUID del usuario (referencia a Users). Al
suprimirse el usuario en Users, estos vínculos se rompen para que ya no identifiquen a nadie.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.orders.repositories.order_repository import OrderRepository

# Creador "borrado": identificador nulo, igual para todos (no vincula pedidos entre sí).
ERASED_USER_ID = UUID(int=0)


def erase_user_data(db: Session, user_id: UUID) -> dict[str, int]:
    return OrderRepository(db).erase_user(user_id, ERASED_USER_ID)
