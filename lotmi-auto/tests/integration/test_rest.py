"""REST 只读可访问、写端点禁写、统一信封。"""

from __future__ import annotations

from fastapi.testclient import TestClient

import app.main as main_module
from app.config import Settings


def test_rest_read_endpoints_and_envelope(monkeypatch, test_settings: Settings) -> None:
    monkeypatch.setattr(main_module, "load_settings", lambda: test_settings)
    with TestClient(main_module.create_app()) as client:
        health = client.get("/api/health").json()
        assert health["ok"] is True and health["data"]["status"] == "ok"

        dashboard = client.get("/api/dashboard?limit=5").json()
        assert set(dashboard) >= {"ok", "data", "request_id"}
        assert dashboard["ok"] is True
        assert dashboard["data"]["data_mode"] == "mock"
        assert dashboard["data"]["products"]["has_more"] is True

        products = client.get("/api/products?limit=2").json()
        assert products["ok"] is True
        assert len(products["data"]["items"]) == 2

        html = client.get("/").text
        assert "演示数据 / Mock" in html


def test_rest_write_endpoints_are_disabled(monkeypatch, test_settings: Settings) -> None:
    monkeypatch.setattr(main_module, "load_settings", lambda: test_settings)
    with TestClient(main_module.create_app()) as client:
        commit = client.post(
            "/api/changes/commit",
            json={
                "confirm_token": "placeholder-token",
                "confirm_actor": "confirmer",
                "confirm_credential": "placeholder-credential",
            },
        ).json()
        assert commit["ok"] is False
        assert commit["error"]["code"] == "E_DRY_RUN"

        prepare = client.post(
            "/api/changes/prepare",
            json={
                "op": "catalog.update_stock",
                "target": "SKU-1001",
                "payload": {"stock": 20},
                "actor": "proposer",
            },
        ).json()
        assert prepare["ok"] is True
        assert prepare["data"]["dry_run"] is True
        assert "confirm_token" in prepare["data"]
