"""Заглушка внешнего платёжного провайдера.

Поведение зависит от поля method:
  card_declined -> платёж отклонён (status=failed)
  card_timeout  -> ответ через 15 секунд (имитация зависшего провайдера)
  любое другое  -> платёж успешен
Результат хранится по payment_id, поэтому повторный вызов не "списывает" второй раз.
"""
import time
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Mock payment provider")
results = {}


class Charge(BaseModel):
    payment_id: int
    amount: int
    method: str
    idempotency_key: Optional[str] = None


@app.post("/charge")
def charge(c: Charge):
    if c.payment_id in results:
        return results[c.payment_id]
    if c.method == "card_timeout":
        time.sleep(15)
    status = "failed" if c.method == "card_declined" else "succeeded"
    res = {"status": status, "provider_payment_id": "mock_" + uuid.uuid4().hex[:12]}
    results[c.payment_id] = res
    return res


@app.get("/charge/{payment_id}")
def get_charge(payment_id: int):
    if payment_id not in results:
        raise HTTPException(404, "Unknown payment")
    return results[payment_id]


@app.get("/health")
def health():
    return {"status": "ok"}
