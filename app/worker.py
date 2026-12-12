"""Фоновый воркер: освобождает просроченные резервы товаров."""
import logging
import time

from app.config import settings
from app.db import SessionLocal
from app.services.inventory import release_expired

logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("golden.worker")


def main():
    log.info("worker started, interval=%ss", settings.WORKER_INTERVAL)
    while True:
        try:
            with SessionLocal() as db:
                n = release_expired(db)
                if n:
                    log.info("released %s expired reservations", n)
        except Exception as e:  # БД может быть ещё не готова (миграции) - пробуем снова
            log.warning("worker iteration failed: %s", e)
        time.sleep(settings.WORKER_INTERVAL)


if __name__ == "__main__":
    main()
