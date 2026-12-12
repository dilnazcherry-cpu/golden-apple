from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cache import cache_get, cache_set
from app.db import get_db
from app.models import Category, Inventory, Product, Review

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
def list_products(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
                  search: Optional[str] = None, category: Optional[int] = None,
                  min_price: Optional[int] = Query(None, ge=0), max_price: Optional[int] = Query(None, ge=0),
                  db: Session = Depends(get_db)):
    key = f"products:{page}:{limit}:{search}:{category}:{min_price}:{max_price}"
    cached = cache_get(key)
    if cached:
        return cached
    conds = []
    if search:
        conds.append(Product.name.ilike(f"%{search}%"))
    if category is not None:
        conds.append(Product.category_id == category)
    if min_price is not None:
        conds.append(Product.price >= min_price)
    if max_price is not None:
        conds.append(Product.price <= max_price)
    total = db.scalar(select(func.count(Product.id)).where(*conds))
    rows = db.execute(
        select(Product, func.coalesce(Inventory.quantity_available, 0))
        .outerjoin(Inventory, Inventory.product_id == Product.id)
        .where(*conds).order_by(Product.id).offset((page - 1) * limit).limit(limit)
    ).all()
    result = {
        "items": [{"id": p.id, "name": p.name, "price": p.price, "currency": "KZT",
                   "category_id": p.category_id, "available": qty > 0} for p, qty in rows],
        "page": page, "limit": limit, "total": total,
    }
    cache_set(key, result, ttl=30)  # допускается небольшое отставание (AP-контур каталога)
    return result


@router.get("/{product_id}")
def get_product(product_id: int, db: Session = Depends(get_db)):
    row = db.execute(
        select(Product, Category.name, func.coalesce(Inventory.quantity_available, 0))
        .join(Category, Category.id == Product.category_id)
        .outerjoin(Inventory, Inventory.product_id == Product.id)
        .where(Product.id == product_id)
    ).first()
    if row is None:
        raise HTTPException(404, "Product not found")
    p, category_name, qty = row
    avg, count = db.execute(select(func.avg(Review.rating), func.count(Review.id))
                            .where(Review.product_id == product_id)).one()
    reviews = db.scalars(select(Review).where(Review.product_id == product_id)
                         .order_by(Review.id.desc()).limit(10)).all()
    return {
        "id": p.id, "name": p.name, "price": p.price, "currency": "KZT",
        "category": {"id": p.category_id, "name": category_name},
        "available": qty > 0, "quantity_available": qty,
        "rating": round(float(avg), 2) if avg is not None else None, "reviews_count": count,
        "reviews": [{"rating": r.rating, "comment": r.comment} for r in reviews],
    }
