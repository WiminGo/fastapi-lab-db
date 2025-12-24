from fastapi import FastAPI, HTTPException, Query, Path, status
from typing import Any, Dict, Optional, List
import sqlite3
import datetime

DB_PATH = "lab.db"

app = FastAPI(title="FastAPI + SQLite (raw)")

# Инициализация БД
with sqlite3.connect(DB_PATH) as conn:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT NOT NULL,
          price REAL NOT NULL,
          description TEXT,
          in_stock INTEGER DEFAULT 1,
          category TEXT DEFAULT 'other',
          created_at TEXT
        );
        """
    )


def row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row[0],
        "name": row[1],
        "price": row[2],
        "description": row[3],
        "in_stock": bool(row[4]),
        "category": row[5],
        "created_at": row[6],
    }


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
    sql = "SELECT id,name,price,description,in_stock,category,created_at FROM items WHERE 1=1"
    params: List[Any] = []
    if q:
        sql += " AND (LOWER(name) LIKE ? OR LOWER(description) LIKE ?)"
        like = f"%{q.lower()}%"
        params.extend([like, like])
    if category is not None:
        sql += " AND category = ?"
        params.append(category)
    if in_stock is not None:
        sql += " AND in_stock = ?"
        params.append(1 if in_stock else 0)
    if sort and sort in ["created_at", "name", "price"]:
        valid_order = "DESC" if order and order.lower() == "desc" else "ASC"
        sql += f" ORDER BY {sort} {valid_order}"
    else:
        # Сортировка по умолчанию - по убыванию created_at
        sql += " ORDER BY created_at DESC"
    sql += " LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(sql, params)
        rows = cur.fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/items/{item_id}", tags=["items"])
def get_item(item_id: int = Path(ge=1)):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "SELECT id,name,price,description,in_stock,category,created_at FROM items WHERE id = ?",
            (item_id,),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Item not found")
    return row_to_dict(row)


@app.post("/items", status_code=status.HTTP_201_CREATED, tags=["items"])
def create_item(payload: Dict[str, Any]):
    validate_item(payload)
    name = payload["name"].strip()
    price = float(payload["price"])
    description = payload.get("description")
    in_stock = 1 if bool(payload.get("in_stock", True)) else 0
    category = payload.get("category", "other")
    created_at = datetime.datetime.now().isoformat()

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO items(name,price,description,in_stock,category,created_at) VALUES (?,?,?,?,?,?)",
            (name, price, description, in_stock, category, created_at),
        )
        item_id = cur.lastrowid
        conn.commit()
    return get_item(item_id)


@app.put("/items/{item_id}", tags=["items"])
def update_item(item_id: int, payload: Dict[str, Any]):
    # читаем текущий
    existing = get_item(item_id)
    # мердж без сложностей
    merged = {**existing, **payload}
    # нормализуем типы
    merged["name"] = str(merged["name"]).strip()
    merged["price"] = float(merged["price"])
    merged["in_stock"] = bool(merged.get("in_stock", True))
    merged.setdefault("category", "other")
    # валидация обязательных
    validate_item(merged)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE items SET name=?, price=?, description=?, in_stock=?, category=? WHERE id=?",
            (
                merged["name"],
                merged["price"],
                merged.get("description"),
                1 if merged["in_stock"] else 0,
                merged.get("category", "other"),
                item_id,
            ),
        )
        conn.commit()
    return get_item(item_id)


@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["items"])
def delete_item(item_id: int = Path(ge=1)):
    # проверим, что есть
    _ = get_item(item_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM items WHERE id=?", (item_id,))
        conn.commit()
    return None