from typing import Optional

from pydantic import BaseModel, Field

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=EMAIL_RE, max_length=255)
    password: str = Field(min_length=8, max_length=72)
    phone: Optional[str] = Field(default=None, max_length=32)
    address: Optional[str] = Field(default=None, max_length=255)


class LoginIn(BaseModel):
    email: str
    password: str


class CartItemIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=100)


class CartItemPatch(BaseModel):
    quantity: int = Field(ge=1, le=100)


class OrderIn(BaseModel):
    delivery_address: str = Field(min_length=1, max_length=255)
    payment_method: str = Field(min_length=1, max_length=50)


class PaymentIn(BaseModel):
    order_id: int
    payment_method: str = Field(min_length=1, max_length=50)
