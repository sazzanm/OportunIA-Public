from __future__ import annotations

import logging

from app.core.security import SecretRedactingFilter, redact_secrets


def test_redact_secrets_masks_query_and_raw_ticket():
    secret = "MY-SECRET-TICKET-1234"
    url = f"https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json?estado=activas&ticket={secret}"
    masked = redact_secrets(url, [secret])

    assert secret not in masked
    assert "ticket=***REDACTED***" in masked


def test_logging_filter_redacts_ticket_in_records():
    secret = "SECRET-TEST-TICKET-9988"
    filt = SecretRedactingFilter(lambda: secret)
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Error llamando a URL con ticket=%s",
        args=(secret,),
        exc_info=None,
    )
    assert filt.filter(record)
    formatted = record.getMessage()
    assert secret not in formatted
    assert "***REDACTED***" in formatted


def test_health_and_settings_never_expose_ticket(api_client):
    health = api_client.get("/api/health")
    assert health.status_code == 200
    assert "SECRET-TEST-TICKET-9988" not in health.text
    assert health.json()["ticket_configured"] is True

    settings_resp = api_client.get("/api/settings")
    assert settings_resp.status_code == 200
    assert "SECRET-TEST-TICKET-9988" not in settings_resp.text
    assert settings_resp.json()["ticket"]["configured"] is True
    assert settings_resp.json()["ticket"]["masked_hint"] == "***9988"


def test_host_guard_blocks_untrusted_host(api_client):
    resp = api_client.get("/api/health", headers={"Host": "evil.example.com"})
    assert resp.status_code == 403
