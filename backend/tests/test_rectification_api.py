"""API 层回归：整改看板、偏差整改清单、旧单号查询与动作回执。"""
from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKBENCH_DB", str(tmp_path / "api.sqlite3"))
    for name in list(sys.modules):
        if name.startswith("app"):
            del sys.modules[name]
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root))
    main = importlib.import_module("app.main")
    from fastapi.testclient import TestClient

    with TestClient(main.app) as test_client:
        yield test_client


def test_board_and_checklist_routes(client):
    board = client.get("/api/rectification/board?region=西区").json()
    assert board["total"] == 1
    assert board["items"][0]["整改区域"] == "西区"
    assert set(board["items"][0]["可执行动作"]) >= {"领取整改", "提交回执"}

    safety = client.get("/api/safety/board").json()
    assert safety["total"] == 2

    checklist = client.get("/api/deviation/31/checklist").json()
    assert checklist["整改区域"] == ["东区", "西区"]
    assert checklist["本轮收齐"] is False
    assert {region["区域"] for region in checklist["分区"]} == {"东区", "西区"}


def test_receipt_action_syncs_to_deviation_checklist(client):
    response = client.post(
        "/api/rectification/2/actions",
        json={"action": "提交回执", "values": {"整改意见": "西区复检通过"}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    receipt_id = body["entry"]["最新回执id"]

    receipt = client.post(
        f"/api/rectification_receipt/{receipt_id}/actions", json={"action": "签收回执"})
    assert receipt.json()["ok"] is True

    checklist = client.get("/api/deviation/31/checklist").json()
    assert checklist["本轮收齐"] is False
    assert checklist["已签收区域"] == ["西区"]
    assert checklist["待办区域"] == ["东区"]

    # 东区仍可办理自己的记录，回执不能互相替代。
    east = client.post("/api/rectification/1/actions", json={"action": "领取整改"}).json()
    assert east["ok"] is True
    assert east["entry"]["status"] == "整改中"


def test_lookup_after_merge(client):
    merged = client.post(
        "/api/deviation/merges",
        json={"values": {"偏差编号": "D31", "重复单号": "D312"}},
    ).json()
    assert merged["ok"] is True

    lookup = client.get("/api/deviation/lookup?number=D312").json()
    assert lookup["有效单号"] == "D31"
    assert lookup["已合并"] is True
    assert lookup["登记来源"] == "手工重复登记"
    assert lookup["合并记录"]

    board = client.get("/api/deviation/rectification/board").json()
    assert [row["偏差编号"] for row in board["items"]] == ["D31"]
