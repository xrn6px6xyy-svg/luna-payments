from app.config import settings
from app.messaging.broker import RETRY_DELAYS_MS, backoff_ms, retry_routing_key


def test_backoff_is_exponential():
    base_ms = int(settings.retry_base_seconds * 1000)
    assert backoff_ms(1) == base_ms
    assert backoff_ms(2) == base_ms * 2
    assert backoff_ms(3) == base_ms * 4


def test_retry_buckets_cover_attempts_before_dlq():
    expected = {backoff_ms(a) for a in range(1, settings.max_delivery_attempts)}
    assert set(RETRY_DELAYS_MS) == expected
    assert len(RETRY_DELAYS_MS) == settings.max_delivery_attempts - 1


def test_retry_routing_key_matches_bucket():
    for attempt in range(1, settings.max_delivery_attempts):
        assert retry_routing_key(attempt) == f"retry.{backoff_ms(attempt)}"


def test_dlq_threshold_is_three_attempts():
    assert settings.max_delivery_attempts == 3
