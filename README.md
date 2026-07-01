# Luna Payments

Асинхронный процессинг платежей. Ручка принимает платёж, отдаёт 202 и обрабатывает его в фоне через эмуляцию шлюза, потом шлёт клиенту вебхук. Основной упор на надёжную доставку, поэтому внутри transactional outbox, идемпотентность и ретраи с экспонентой + DLQ.

## Стек

FastAPI, Pydantic v2, SQLAlchemy 2.0 async (asyncpg), PostgreSQL, RabbitMQ через FastStream, Alembic, docker-compose.

## Запуск

```bash
docker compose up --build      # или make up
bash scripts/smoke.sh          # или make smoke, e2e-проверка
```

Поднимает postgres, rabbitmq, api (http://localhost:8000, docs на `/docs`) и consumer с outbox relay.

Ручки платежей требуют заголовок `X-API-Key` (значение из `API_KEY`, по умолчанию `dev-secret-key`). `/health` открыт. Приёмник `/debug/webhook-sink` для e2e поднимается только при `DEBUG=true`.

## API

### POST /api/v1/payments

```
Headers: X-API-Key, Idempotency-Key (обязателен), Content-Type: application/json
```

Ответ `202 Accepted` с `payment_id` и статусом `pending`.

```bash
curl -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: dev-secret-key" \
  -H "Idempotency-Key: order-42" \
  -H "Content-Type: application/json" \
  -d '{"amount":"1500.00","currency":"RUB","description":"Оплата заказа 42","metadata":{"order_id":42},"webhook_url":"http://api:8000/debug/webhook-sink"}'
```

Повтор с тем же `Idempotency-Key` и телом вернёт тот же платёж без дубля. Тот же ключ с другим телом отклоняется как `409 Conflict`.

### GET /api/v1/payments/{payment_id}

Карточка платежа со статусом (`pending` / `succeeded` / `failed`), суммой, метаданными и датами.

## Ключевые решения

- **Outbox.** Событие `payment.created` пишу в таблицу `outbox` той же транзакцией, что и сам платёж, а публикует в брокер отдельный relay-цикл. Публиковать прямо из ручки нельзя, разъедется с транзакцией при падении публикации. Гарантия at-least-once.
- **Идемпотентность.** `Idempotency-Key` под unique-ограничением, рядом sha256 нормализованного тела, гонка одинаковых ключей ловится через нарушение уникальности. Consumer тоже идемпотентен на повторную доставку. Статус меняю compare-and-set только из `pending`, вебхук не шлю повторно по `webhook_delivered_at`, в payload есть `event_id` для дедупа на клиенте.
- **Ретраи и DLQ.** Экспонента без плагина delayed-message. На каждый уровень задержки своя очередь `payments.retry.<ms>` с queue-level TTL, по истечении TTL RabbitMQ возвращает сообщение в основной обменник на ключ `new` (снова в `payments.new`). Отдельная очередь на бакет убирает head-of-line blocking. Счётчик попыток в `x-attempts`, после 3 попыток сообщение уходит в `payments.dlq`. Все публикации `persist=True`, чтобы переживать рестарт брокера.

## Компромиссы и что доделал бы

- Exactly-once не обещаю, доставка at-least-once, спасает идемпотентность обработки.
- Relay пока в одном процессе. Для нескольких инстансов добавил бы `SELECT ... FOR UPDATE SKIP LOCKED`.
- Обработка платежа это эмуляция по ТЗ (sleep + random), реального шлюза нет.
- В прод дотянул бы реконсиляцию и алерты по DLQ, метрики по очередям и статусам, подпись вебхука (HMAC), TTL и чистку idempotency-ключей.
