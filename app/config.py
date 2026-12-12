import os


class Settings:
    DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://golden:golden@localhost:5432/golden")
    REDIS_URL = os.getenv("REDIS_URL", "")
    PAYMENT_URL = os.getenv("PAYMENT_URL", "http://localhost:8081")
    PAYMENT_TIMEOUT = float(os.getenv("PAYMENT_TIMEOUT", "5"))
    JWT_SECRET = os.getenv("JWT_SECRET", "change-me-in-production")
    JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "120"))
    RESERVATION_MINUTES = int(os.getenv("RESERVATION_MINUTES", "15"))
    RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "600"))
    WORKER_INTERVAL = int(os.getenv("WORKER_INTERVAL", "30"))
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
