# Золотое Яблоко — backend интернет-магазина (СРСП, часть 2)

Реализация проекта из части 1 (СРС «Проектирование архитектуры интернет-магазина»): REST API, PostgreSQL,
Redis, заглушка платёжного провайдера, фоновый воркер, Docker, тесты.

## Состав системы (docker-compose)

| Сервис | Назначение | Порт |
|---|---|---|
| `api` | FastAPI: auth, каталог, корзина, заказы, оплата, доставка (модули Catalog/Cart/Order/Inventory/Payment/Delivery) | 8000 |
| `worker` | освобождает просроченные резервы товаров (раз в 30 с) | — |
| `postgres` | основная БД (12 таблиц из ER-диаграммы) | внутри сети |
| `redis` | кэш каталога и ограничение частоты запросов | внутри сети |
| `payment-service` | mock внешнего платёжного провайдера | 8081 |

## Запуск

Нужен только Docker Desktop.

```bash
docker compose up --build
```

При старте автоматически: применяются миграции Alembic → заполняется БД тестовыми данными (`seed.py`) → запускается API.
Готово, когда в логах появится `Uvicorn running on http://0.0.0.0:8000`.

* Swagger (OpenAPI): http://localhost:8000/docs
* Проверка живости: http://localhost:8000/health

Остановить: `Ctrl+C`, затем `docker compose down`. Сбросить БД полностью: `docker compose down -v`.

## Тестовые пользователи (seed)

| Email | Пароль | Роль |
|---|---|---|
| customer1@golden.kz | Customer123 | покупатель |
| customer2@golden.kz | Customer123 | покупатель |
| staff@golden.kz | Staff12345 | сотрудник |
| admin@golden.kz | Admin12345 | администратор |

## Тесты

Запускаются внутри контейнера `api` (когда система уже запущена):

```bash
docker compose exec api pytest -v
```

Покрыто: регистрация/вход, 401/400/404/409, каталог (пагинация, поиск, фильтры), корзина,
создание заказа, идемпотентность заказа и платежа, **конкурентная покупка последнего товара (нет overselling)**,
освобождение просроченного резерва, оплата (успех / отказ / таймаут провайдера).
Тест таймаута занимает около 16 секунд.

## API (базовый адрес `/api/v1`)

| Метод | Эндпоинт | Назначение | Auth | Успех |
|---|---|---|---|---|
| POST | /auth/register | Регистрация | нет | 201 |
| POST | /auth/login | Вход, возвращает JWT | нет | 200 |
| GET | /products | Список (page, limit, search, category, min_price, max_price) | нет | 200 |
| GET | /products/{id} | Карточка товара | нет | 200 |
| GET | /cart | Просмотр корзины | да | 200 |
| POST | /cart/items | Добавить товар | да | 201 |
| PATCH | /cart/items/{id} | Изменить количество (`{id}` — ID товара) | да | 200 |
| DELETE | /cart/items/{id} | Удалить позицию (`{id}` — ID товара) | да | 204 |
| POST | /orders | Создать заказ (заголовок `Idempotency-Key`) | да | 201 (повтор: 200) |
| GET | /orders | Заказы пользователя (page, limit) | да | 200 |
| GET | /orders/{id} | Заказ | да | 200 |
| POST | /payments | Оплата (заголовок `Idempotency-Key`) | да | 201 (повтор: 200) |
| GET | /payments/{id} | Статус платежа | да | 200 |
| GET | /orders/{id}/delivery | Доставка | да | 200 |

Ошибки: 400, 401, 403, 404, 409 (нет товара / конфликт состояния), 429, 500, 503.

Методы с авторизацией требуют заголовок `Authorization: Bearer <token>`.
Способы оплаты для mock: `card`, `kaspi` — успех; `card_declined` — отказ; `card_timeout` — провайдер «зависает» на 15 с.

## Примеры запросов (curl)

```bash
# 1. Вход
curl -X POST http://localhost:8000/api/v1/auth/login -H "Content-Type: application/json" \
  -d '{"email":"customer1@golden.kz","password":"Customer123"}'
# -> {"access_token":"<TOKEN>", ...}

# 2. Каталог
curl "http://localhost:8000/api/v1/products?page=1&limit=20&search=крем"

# 3. Добавить товар в корзину
curl -X POST http://localhost:8000/api/v1/cart/items -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" -d '{"product_id":1,"quantity":2}'

# 4. Создать заказ (повтор с тем же ключом не создаёт дубликат)
curl -X POST http://localhost:8000/api/v1/orders -H "Authorization: Bearer <TOKEN>" \
  -H "Idempotency-Key: order-001" -H "Content-Type: application/json" \
  -d '{"delivery_address":"Алматы, пр. Абая 1","payment_method":"card"}'

# 5. Оплатить
curl -X POST http://localhost:8000/api/v1/payments -H "Authorization: Bearer <TOKEN>" \
  -H "Idempotency-Key: pay-001" -H "Content-Type: application/json" \
  -d '{"order_id":1,"payment_method":"card"}'

# 6. Доставка
curl http://localhost:8000/api/v1/orders/1/delivery -H "Authorization: Bearer <TOKEN>"
```
(В Windows PowerShell проще пользоваться Swagger: http://localhost:8000/docs → кнопка **Authorize**.)

## Как устроено резервирование товара (этап 5 части 1)

1. `POST /orders` в одной транзакции: создаёт заказ, для каждой позиции выполняет
   `UPDATE inventory SET quantity_available = quantity_available - N WHERE product_id = ? AND quantity_available >= N`.
   Если затронуто 0 строк — откат и 409. Так проверка и списание атомарны, overselling невозможен.
2. Для каждой позиции создаётся запись в `reservations` (ACTIVE, срок 15 минут).
3. Успешная оплата переводит резервы в CONFIRMED, заказ — в `paid`, создаёт доставку.
4. Воркер переводит просроченные резервы в EXPIRED, возвращает остаток и отменяет неоплаченный заказ.
5. Идемпотентность: `UNIQUE(user_id, idempotency_key)` в `orders` и `UNIQUE(order_id, idempotency_key)` в `payments`.

## Конфигурация

Все настройки — через переменные окружения (см. `.env.example` и `docker-compose.yml`):
`DATABASE_URL`, `REDIS_URL`, `PAYMENT_URL`, `JWT_SECRET`, `RESERVATION_MINUTES`, `RATE_LIMIT_PER_MIN`, `LOG_LEVEL`.

## Структура

```
app/            backend (main.py, models.py, routers/, services/, worker.py)
alembic/        миграции БД
mock_payment/   заглушка платёжного провайдера
tests/          интеграционные тесты (pytest + HTTP)
seed.py         тестовые данные
Dockerfile, docker-compose.yml
```
