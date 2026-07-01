#!/usr/bin/env bash
# End-to-end проверка: создать платёж, проверить идемпотентность, дождаться обработки.
# Требует поднятый стек (docker compose up). Запуск: bash scripts/smoke.sh
set -euo pipefail

BASE="${BASE:-http://localhost:8000}"
API_KEY="${API_KEY:-dev-secret-key}"
# webhook_url должен быть доступен из контейнера consumer, поэтому имя сервиса api
WEBHOOK="${WEBHOOK:-http://api:8000/debug/webhook-sink}"
IDEMP="smoke-$(date +%s)"

echo "1) health"
curl -sf "$BASE/health"; echo

echo "2) create payment (Idempotency-Key=$IDEMP)"
RESP=$(curl -sf -X POST "$BASE/api/v1/payments" \
  -H "X-API-Key: $API_KEY" \
  -H "Idempotency-Key: $IDEMP" \
  -H "Content-Type: application/json" \
  -d "{\"amount\": \"100.50\", \"currency\": \"RUB\", \"description\": \"smoke\", \"metadata\": {\"order\": 1}, \"webhook_url\": \"$WEBHOOK\"}")
echo "$RESP"
PID=$(echo "$RESP" | python3 -c 'import sys,json; print(json.load(sys.stdin)["payment_id"])')

echo "3) idempotent repeat (тот же ключ -> тот же payment_id, без дубля)"
RESP2=$(curl -sf -X POST "$BASE/api/v1/payments" \
  -H "X-API-Key: $API_KEY" \
  -H "Idempotency-Key: $IDEMP" \
  -H "Content-Type: application/json" \
  -d "{\"amount\": \"100.50\", \"currency\": \"RUB\", \"description\": \"smoke\", \"metadata\": {\"order\": 1}, \"webhook_url\": \"$WEBHOOK\"}")
PID2=$(echo "$RESP2" | python3 -c 'import sys,json; print(json.load(sys.stdin)["payment_id"])')
[ "$PID" = "$PID2" ] && echo "OK: идемпотентность ($PID)" || { echo "FAIL: разные id $PID != $PID2"; exit 1; }

echo "4) no api key -> 401"
CODE=$(curl -s -o /dev/null -w "%{http_code}" -X GET "$BASE/api/v1/payments/$PID")
[ "$CODE" = "401" ] && echo "OK: 401 без ключа" || { echo "FAIL: код $CODE"; exit 1; }

echo "5) poll until processed"
for i in $(seq 1 15); do
  sleep 1
  ST=$(curl -sf "$BASE/api/v1/payments/$PID" -H "X-API-Key: $API_KEY" | python3 -c 'import sys,json; print(json.load(sys.stdin)["status"])')
  echo "  status=$ST"
  if [ "$ST" = "succeeded" ] || [ "$ST" = "failed" ]; then
    echo "OK: платёж обработан со статусом $ST"
    exit 0
  fi
done
echo "FAIL: платёж не обработался за отведённое время"; exit 1
