from fastapi import FastAPI, HTTPException, Query, Path, status
from typing import Any, Dict, Optional, List
from sqlalchemy import create_engine, select
from sqlalchemy.orm import declarative_base, mapped_column, Mapped, Session
from sqlalchemy.types import Integer, String, Float
import datetime

DATABASE_URL = "sqlite:///lab.db"
engine = create_engine(DATABASE_URL, echo=False, future=True)
Base = declarative_base()

class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    in_stock: Mapped[int] = mapped_column(Integer, default=1)
    category: Mapped[str] = mapped_column(String, default="other")
    created_at: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price,
            "description": self.description,
            "in_stock": bool(self.in_stock),
            "category": self.category,
            "created_at": self.created_at,
        }

# Создаём таблицу, если нет
Base.metadata.create_all(engine)

app = FastAPI(title="FastAPI + SQLite (ORM)")


def validate_item(data: Dict[str, Any]):
    if not isinstance(data, dict):
        raise HTTPException(400, "Body must be a JSON object")
    if "name" not in data or not isinstance(data["name"], str) or len(data["name"].strip()) < 2:
        raise HTTPException(400, "Invalid or missing 'name'")
    if "price" not in data or not isinstance(data["price"], (int, float)) or data["price"] < 0:
        raise HTTPException(400, "Invalid or missing 'price'")
    if "category" in data and not isinstance(data["category"], str):
        raise HTTPException(400, "Field 'category' must be a string")


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


@app.get("/items", tags=["items"])
def list_items(
    q: Optional[str] = Query(None, description="поиск по имени/описанию"),
    category: Optional[str] = Query(None, description="фильтр по категории"),
    in_stock: Optional[bool] = Query(None),
    sort: Optional[str] = Query(None, description="поле для сортировки (created_at, name, price)"),
    order: Optional[str] = Query("desc", description="порядок сортировки (asc, desc)"),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    with Session(engine) as session:
        stmt = select(Item)
        if q:
            ql = f"%{q.lower()}%"
            # SQLite: LOWER() поддерживается
            stmt = stmt.where((Item.name.ilike(ql)) | (Item.description.ilike(ql)))
        if category is not None:
            stmt = stmt.where(Item.category == category)
        if in_stock is not None:
            stmt = stmt.where(Item.in_stock == (1 if in_stock else 0))
        if sort and sort in ["created_at", "name", "price"]:
            sort_column = getattr(Item, sort)
            if order and order.lower() == "desc":
                stmt = stmt.order_by(sort_column.desc())
            else:
                stmt = stmt.order_by(sort_column.asc())
        else:
            stmt = stmt.order_by(Item.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        items = session.scalars(stmt).all()
        return [i.to_dict() for i in items]


@app.get("/items/{item_id}", tags=["items"])
def get_item(item_id: int = Path(ge=1)):
    with Session(engine) as session:
        obj = session.get(Item, item_id)
        if not obj:
            raise HTTPException(404, "Item not found")
        return obj.to_dict()


@app.post("/items", status_code=status.HTTP_201_CREATED, tags=["items"])
def create_item(payload: Dict[str, Any]):
    validate_item(payload)
    now = datetime.datetime.now().isoformat()
    obj = Item(
        name=payload["name"].strip(),
        price=float(payload["price"]),
        description=payload.get("description"),
        in_stock=1 if bool(payload.get("in_stock", True)) else 0,
        category=payload.get("category", "other"),
        created_at=now,
    )
    with Session(engine) as session:
        session.add(obj)
        session.commit()
        session.refresh(obj)
        return obj.to_dict()


@app.put("/items/{item_id}", tags=["items"])
def update_item(item_id: int, payload: Dict[str, Any]):
    with Session(engine) as session:
        obj = session.get(Item, item_id)
        if not obj:
            raise HTTPException(404, "Item not found")
        # мердж и валидация
        merged = obj.to_dict() | payload
        validate_item(merged)
        obj.name = merged["name"].strip()
        obj.price = float(merged["price"])
        obj.description = merged.get("description")
        obj.in_stock = 1 if bool(merged.get("in_stock", True)) else 0
        obj.category = merged.get("category", "other")
        session.commit()
        session.refresh(obj)
        return obj.to_dict()


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["items"])
def delete_item(item_id: int = Path(ge=1)):
    with Session(engine) as session:
        obj = session.get(Item, item_id)
        if not obj:
            raise HTTPException(404, "Item not found")
        session.delete(obj)
        session.commit()
    return None
