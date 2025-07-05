import uuid
from sqlalchemy.orm import Session

from app.models import Item
from app.schemas import ItemCreate


def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -> Item:
    # Convertir el esquema Pydantic en un dict, añadir el owner_id y construir el modelo
    item_data = item_in.model_dump()
    db_item = Item(**item_data, owner_id=owner_id)

    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item

