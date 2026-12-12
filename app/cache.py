"""Redis: кэш каталога и ограничение частоты запросов. Если Redis недоступен - работаем без него."""
import json
import time

import redis

from app.config import settings

_client = None


def client():
    global _client
    if _client is None and settings.REDIS_URL:
        _client = redis.Redis.from_url(settings.REDIS_URL, socket_timeout=0.3,
                                       socket_connect_timeout=0.3, decode_responses=True)
    return _client


def cache_get(key):
    try:
        value = client().get(key)
        return json.loads(value) if value else None
    except Exception:
        return None


def cache_set(key, value, ttl=30):
    try:
        client().setex(key, ttl, json.dumps(value))
    except Exception:
        pass


def rate_limit_exceeded(ip: str) -> bool:
    if settings.RATE_LIMIT_PER_MIN <= 0:
        return False
    try:
        c = client()
        key = f"rl:{ip}:{int(time.time() // 60)}"
        count = c.incr(key)
        if count == 1:
            c.expire(key, 70)
        return count > settings.RATE_LIMIT_PER_MIN
    except Exception:
        return False
