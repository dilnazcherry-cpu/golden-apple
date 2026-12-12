from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Cart, CartItem, Inventory, Product, User
from app.schemas import CartItemIn, CartItemPatch
from app.security import current_user

router = APIRouter(prefix="/cart", tags=["cart"])


def get_cart(db: Session, user: User):
    return db.scalar(select(Cart).where(Cart.user_id == user.id).order_by(Cart.id))


def cart_view(db: Session, user: User):
    cart = get_cart(db, user)
    items, total = [], 0
    if cart:
        rows = db.execute(
            select(CartItem, Product).join(Product, Product.id == CartItem.product_id)
            .where(CartItem.cart_id == cart.id).order_by(CartItem.id)
        ).all()
        for ci, p in rows:
            subtotal = p.price * ci.quantity  # стоимость пересчитывается на сервере
            total += subtotal
            items.append({"product_id": p.id, "name": p.name, "price": p.price,
                          "quantity": ci.quantity, "subtotal": subtotal})
    return {"cart_id": cart.id if cart else None, "items": items, "total": total, "currency": "KZT"}


def available(db: Session, product_id: int) -> int:
    return db.scalar(select(Inventory.quantity_available).where(Inventory.product_id == product_id)) or 0


@router.get("")
def view_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cart_view(db, user)


@router.post("/items", status_code=201)
def add_item(body: CartItemIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if db.get(Product, body.product_id) is None:
        raise HTTPException(404, "Product not found")
    cart = get_cart(db, user)
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    item = db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == body.product_id))
    new_qty = body.quantity + (item.quantity if item else 0)
    if new_qty > available(db, body.product_id):
        db.rollback()
        raise HTTPException(409, "Not enough items in stock")
    if item:
        item.quantity = new_qty
    else:
        db.add(CartItem(cart_id=cart.id, product_id=body.product_id, quantity=body.quantity))
    db.commit()
    return cart_view(db, user)


def find_item(db: Session, user: User, product_id: int):
    cart = get_cart(db, user)
    if cart is None:
        return None
    return db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product_id))


@router.patch("/items/{product_id}")
def change_quantity(product_id: int, body: CartItemPatch, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    item = find_item(db, user, product_id)
    if item is None:
        raise HTTPException(404, "Item not in cart")
    if body.quantity > available(db, product_id):
        raise HTTPException(409, "Not enough items in stock")
    item.quantity = body.quantity
    db.commit()
    return cart_view(db, user)


@router.delete("/items/{product_id}", status_code=204)
def remove_item(product_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = find_item(db, user, product_id)
    if item is None:
        raise HTTPException(404, "Item not in cart")
    db.delete(item)
    db.commit()
    return Response(status_code=204)
