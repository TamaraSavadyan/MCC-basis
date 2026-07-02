# Payment Processing Service

Асинхронный микросервис обработки платежей: REST API, Outbox pattern, RabbitMQ consumer, webhook-уведомления.

## Стек

- **FastAPI** + Pydantic v2 — REST API
- **SQLAlchemy 2.0** (async) + **PostgreSQL** — хранение данных
- **Alembic** — миграции
- **RabbitMQ** + **FastStream** — брокер сообщений
- **Docker Compose** — локальный запуск

## Архитектура

```
Client ──POST /payments──▶ API ──▶ PostgreSQL (payments + outbox)
                              │
                              └── Outbox Publisher ──▶ RabbitMQ (payments.new)
                                                            │
                                                            ▼
                                                      Consumer
                                                            │
                                    ┌───────────────────────┼───────────────────────┐
                                    ▼                       ▼                       ▼
                              Эмуляция              Обновление статуса         Webhook
                              (2-5 сек)             в PostgreSQL            (retry ×3)
```

### Outbox pattern

Платёж и событие `payments.new` сохраняются в одной транзакции. Фоновый publisher читает неопубликованные записи из таблицы `outbox` (`SELECT … FOR UPDATE SKIP LOCKED`) и отправляет их в RabbitMQ. Это гарантирует, что событие не потеряется при сбое брокера.

### Идемпотентность

Заголовок `Idempotency-Key` обязателен. Повторный запрос с тем же ключом возвращает уже созданный платёж без дублирования.

### Retry и DLQ

- **Webhook**: до 3 попыток с экспоненциальной задержкой (1с, 2с, 4с)
- **Сообщения**: при ошибке обработки — повторная публикация с заголовком `x-retry-count`; после 3 неудач — Dead Letter Queue (`payments.dlq`)

## Быстрый старт

См. раздел [Локальная разработка](#локальная-разработка).

Сервисы после запуска:
| Сервис   | URL                          |
|----------|------------------------------|
| API      | http://localhost:8000        |
| Swagger  | http://localhost:8000/docs   |
| RabbitMQ | http://localhost:15672 (guest/guest) |

## API

Аутентификация: заголовок `X-API-Key` (значение из `.env.example`).

### Создать платёж

```bash
curl -X POST http://localhost:8000/api/v1/payments \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-secret-api-key" \
  -H "Idempotency-Key: order-123" \
  -d '{
    "amount": "1500.00",
    "currency": "RUB",
    "description": "Оплата заказа #123",
    "metadata": {"order_id": "123"},
    "webhook_url": "https://webhook.site/your-unique-id"
  }'
```

Ответ `202 Accepted`:
```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "pending",
  "created_at": "2026-06-30T12:00:00Z"
}
```

### Получить платёж

```bash
curl http://localhost:8000/api/v1/payments/{payment_id} \
  -H "X-API-Key: dev-secret-api-key"
```

### Webhook payload

После обработки consumer отправляет POST на `webhook_url`:

```json
{
  "payment_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "succeeded",
  "amount": "1500.00",
  "currency": "RUB",
  "processed_at": "2026-06-30T12:00:05Z"
}
```

## Локальная разработка

Запуск только через Docker. Перед стартом `api` и `consumer` автоматически применяются миграции и прогоняются тесты — без успешного прохождения сервисы не поднимутся.

```bash
git clone https://github.com/TamaraSavadyan/MCC-basis.git
cd MCC-basis
cp .env.example .env
docker compose up --build
```

Порядок запуска:

1. **postgres**, **rabbitmq** — ожидание healthcheck
2. **migrate** — `alembic upgrade head`
3. **test** — `pytest`
4. **api**, **consumer** — только если миграции и тесты прошли успешно

Остановить:

```bash
docker compose down
```

Пересобрать с нуля:

```bash
docker compose down -v
docker compose up --build
```

## Структура проекта

```
app/
├── api/           # REST endpoints, auth
├── broker/        # RabbitMQ consumer, DLQ
├── clients/       # Webhook, payment gateway
├── models/        # SQLAlchemy models (payments, outbox)
├── repositories/  # DB access
├── schemas/       # Pydantic DTO
├── services/      # Business logic, outbox publisher
├── config.py
├── database.py
└── main.py
tests/             # Unit tests
alembic/           # Миграции
docker-compose.yml
```

## Переменные окружения

См. `.env.example` (скопировать в `.env` перед запуском):
- `API_KEY` — ключ для `X-API-Key`
- `DATABASE_URL` — PostgreSQL (asyncpg)
- `RABBITMQ_URL` — подключение к RabbitMQ
- `OUTBOX_POLL_INTERVAL_SECONDS` — интервал опроса outbox
- `WEBHOOK_MAX_RETRIES` / `WEBHOOK_RETRY_BASE_DELAY_SECONDS` — retry webhook
