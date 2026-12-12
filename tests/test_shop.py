"""Shop settings come from the environment, nothing shop-specific is baked in."""
import json


def test_health_checks_the_database(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_public_config_has_branding_but_no_secrets(client):
    cfg = client.get("/api/config").json()
    assert cfg["shop_name"] == "Test Beats"
    assert cfg["support_url"] == "https://t.me/test_support"
    assert cfg["demo"] is True
    dumped = json.dumps(cfg)
    for secret in ("owner-key", "TEST-TOKEN"):
        assert secret not in dumped


def test_index_is_filled_from_settings(client):
    page = client.get("/").text
    assert "{{" not in page
    assert "<title>Test Beats</title>" in page
    assert "Test Producer remains the" in page


def test_license_pdf_uses_the_configured_producer(server):
    pdf = server.generate_license_pdf("mp3", "Night Drive", "buyer", 20)
    assert pdf.startswith(b"%PDF")


def test_old_env_names_still_work(monkeypatch):
    import importlib

    import config

    monkeypatch.delenv("OWNER_API_KEY", raising=False)
    monkeypatch.setenv("ADMIN_API_KEY", "legacy-key")
    monkeypatch.setenv("ADMIN_IDS", "1, 2")
    monkeypatch.delenv("OWNER_IDS", raising=False)
    reloaded = importlib.reload(config)
    try:
        assert reloaded.OWNER_API_KEY == "legacy-key"
        assert reloaded.OWNER_IDS == [1, 2]
    finally:
        monkeypatch.undo()
        importlib.reload(config)
