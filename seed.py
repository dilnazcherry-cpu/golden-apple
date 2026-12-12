"""Заполнение БД тестовыми данными. Безопасно запускать повторно (если данные есть - пропускает)."""
from sqlalchemy import func, select

from app import models as m
from app.db import SessionLocal
from app.security import hash_password

CATEGORIES = ["Уход за кожей", "Парфюмерия", "Макияж", "Волосы", "Для тела"]

# (название, цена в тенге, индекс категории, остаток)
PRODUCTS = [
    ("Увлажняющий крем", 12000, 0, 50), ("Сыворотка с витамином C", 18500, 0, 30),
    ("Мицеллярная вода", 6500, 0, 80), ("Маска для лица глиняная", 5400, 0, 40),
    ("Парфюмерная вода Rose", 25000, 1, 20), ("Туалетная вода Citrus", 19000, 1, 25),
    ("Духи Limited Edition (остаток 1)", 45000, 1, 1), ("Помада матовая красная", 7200, 2, 60),
    ("Тушь для ресниц", 8900, 2, 45), ("Тональный крем", 11500, 2, 35),
    ("Шампунь восстанавливающий", 5900, 3, 70), ("Маска для волос", 7800, 3, 40),
    ("Масло для волос", 6300, 3, 30), ("Лосьон для тела", 6100, 4, 55), ("Скраб для тела кофейный", 4800, 4, 0),
]


def seed():
    with SessionLocal() as db:
        if db.scalar(select(func.count(m.User.id))) > 0:
            print("seed: database already has data, skipping")
            return
        users = [
            ("Admin", "admin@golden.kz", "Admin12345", "admin"),
            ("Staff", "staff@golden.kz", "Staff12345", "staff"),
            ("Aigerim", "customer1@golden.kz", "Customer123", "customer"),
            ("Dana", "customer2@golden.kz", "Customer123", "customer"),
        ]
        objs = [m.User(name=n, email=e, password_hash=hash_password(p), role=r, address="Алматы")
                for n, e, p, r in users]
        db.add_all(objs)
        cats = [m.Category(name=n) for n in CATEGORIES]
        db.add_all(cats)
        db.flush()
        prods = []
        for name, price, ci, qty in PRODUCTS:
            p = m.Product(name=name, price=price, category_id=cats[ci].id)
            db.add(p)
            db.flush()
            db.add(m.Inventory(product_id=p.id, quantity_available=qty))
            prods.append(p)
        db.add_all([
            m.Review(user_id=objs[2].id, product_id=prods[0].id, rating=5, comment="Отличный крем"),
            m.Review(user_id=objs[3].id, product_id=prods[0].id, rating=4, comment="Хорошо увлажняет"),
            m.Review(user_id=objs[2].id, product_id=prods[4].id, rating=5, comment="Стойкий аромат"),
        ])
        db.commit()
        print("seed: done")


if __name__ == "__main__":
    seed()
