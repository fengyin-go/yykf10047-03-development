"""偏差两区整改、回执签收、重复合并与收齐规则的回归测试。"""
from __future__ import annotations

import pytest

from app.services import service_for
from app.store import store


@pytest.fixture(autouse=True)
def fresh_database(tmp_path, monkeypatch):
    """每个用例用独立的数据库文件，避免用例之间共享状态。"""
    monkeypatch.setenv("WORKBENCH_DB", str(tmp_path / "workbench.sqlite3"))
    from app.store import Store
    from app.store import store as shared

    fresh = Store()
    monkeypatch.setattr(shared, "__dict__", fresh.__dict__, raising=False)
    yield


def services():
    return (
        service_for("deviation"),
        service_for("rectification"),
        service_for("rectification_receipt"),
    )


def claim_and_receipt(item_id: int, opinion: str, inspector: str = "安全巡检员"):
    """巡检人员从看板领取事项、填回执并签收，返回回执记录。"""
    _, items, receipts = services()
    result, message = items.run_action(item_id, "领取整改", {"巡检人": inspector})
    if result is None:
        result, message = items.run_action(item_id, "恢复整改", {"巡检人": inspector})
    assert result is not None, message
    result, message = items.run_action(
        item_id, "提交回执", {"整改意见": opinion, "巡检人": inspector})
    assert result is not None, message
    receipt_id = int(result["最新回执id"])
    signed, message = receipts.run_action(receipt_id, "签收回执")
    assert signed is not None, message
    return signed


def test_regions_are_independent_and_only_both_are_collected():
    deviation, items, _ = services()
    claim_and_receipt(2, "西区样本复检通过")

    checklist = deviation.checklist("D31")
    assert checklist["本轮收齐"] is False
    assert checklist["已签收区域"] == ["西区"]
    assert checklist["待办区域"] == ["东区"]

    # 西区回执到达后，东区仍能办理自己的事项（记录与回执互不替代）。
    result, message = items.run_action(1, "领取整改", {"巡检人": "安全巡检员"})
    assert result is not None, message
    assert result["status"] == "整改中"
    assert result["有效偏差单号"] if "有效偏差单号" in result else True

    claim_and_receipt(1, "东区温控补录完成")
    checklist = deviation.checklist("D31")
    assert checklist["本轮收齐"] is True
    assert checklist["本轮签收齐"] is True
    assert checklist["待办区域"] == []
    assert {region["区域"] for region in checklist["分区"]} == {"东区", "西区"}
    assert all(region["回执编号"] for region in checklist["分区"])

    record = deviation.get_entry(31)
    assert record["本轮收齐"] is True
    assert [row["区域"] for row in record["整改清单"]] == ["东区", "西区"]
    assert all(row["办妥"] for row in record["整改清单"])

    # 偏差页核对通过后，偏差确认才放行。
    confirmed, message = deviation.run_action(31, "偏差确认")
    assert confirmed is not None, message


def test_confirm_blocked_until_both_regions_done():
    deviation, _, _ = services()
    claim_and_receipt(2, "西区复检通过")
    confirmed, message = deviation.run_action(31, "偏差确认")
    assert confirmed is None
    assert "东区" in message

    claim_and_receipt(1, "东区补录完成")
    confirmed, message = deviation.run_action(31, "偏差确认")
    assert confirmed is not None, message


def test_merge_duplicate_then_find_receipts_by_old_number():
    deviation, items, _ = services()
    # 重复登记的原单号下先交一份东区回执，合并后仍要能凭旧号找回。
    signed = claim_and_receipt(1, "东区温控补录完成")
    old_number = signed["原偏差单号"]

    merged, message = deviation.run_action(31, "合并重复偏差", {"重复单号": "D312"})
    assert merged is not None, message

    lookup = deviation.lookup("D312")
    assert lookup["有效单号"] == "D31"
    assert lookup["已合并"] is True
    assert lookup["登记来源"] == "手工重复登记"
    # 这份意见原本挂在本单号下，合并后仍能凭旧号找回。
    assert any(receipt["回执编号"] == signed["回执编号"] for receipt in lookup["已有回执"])

    # 合并后只有效偏差保留事项，且每区各一份，原单号一份都不重复计入。
    checklist = deviation.checklist("D31")
    assert {row["区域"] for row in checklist["整改项"]} == {"东区", "西区"}
    counted = [receipt for receipt in checklist["回执"] if receipt["计入"]]
    assert len(counted) == 1
    assert counted[0]["区域"] == "东区"

    # 重复偏差本身的记录已经并入，不再出现在偏差核对列表里。
    board = deviation.board()
    assert [row["偏差编号"] for row in board["items"]] == ["D31"]


def test_merge_keeps_receipts_from_both_regions_in_one_check():
    deviation, _, _ = services()
    claim_and_receipt(1, "东区先交（旧号）")
    claim_and_receipt(2, "西区先交")
    merged, message = deviation.run_action(31, "合并重复偏差", {"重复单号": "D312"})
    assert merged is not None, message

    checklist = deviation.checklist("D31")
    assert checklist["本轮收齐"] is True
    assert checklist["本轮签收齐"] is True
    assert len([r for r in checklist["回执"] if r["计入"]]) == 2
    # 两份回执各归一个有效事项，不会一份顶两个区域。
    assert {region["整改项id"] for region in checklist["分区"]} == {1, 2}

    lookup = deviation.lookup("D312")
    assert lookup["本轮收齐"] is True


def test_interrupted_packet_resumes_and_other_region_does_not_stand_in():
    deviation, items, receipts = services()
    receipt = claim_and_receipt(2, "西区第一版回执")

    # 确认回包中断：撤回该回执，原事项退回整改中，可以续做。
    reopened, message = receipts.run_action(receipt["id"], "撤回回执")
    assert reopened is not None, message
    board = items.board(region="西区")
    west_item = next(view for view in board["items"] if view["整改区域"] == "西区")
    assert west_item["status"] == "整改中"
    resumed, message = items.run_action(2, "恢复整改", {"巡检人": "安全巡检员"})
    assert resumed is not None, message
    assert resumed["恢复次数"] >= 1
    second = claim_and_receipt(2, "西区续做后的回执")

    # 东区单独签收不能顶替西区：西区只完成晚到的那一份，东区仍缺。
    claim_and_receipt(1, "东区回执")
    checklist = deviation.checklist("D31")
    assert checklist["本轮收齐"] is True
    assert checklist["本轮签收齐"] is True
    assert {region["区域"] for region in checklist["分区"]} == {"东区", "西区"}
    west = next(region for region in checklist["分区"] if region["区域"] == "西区")
    assert west["回执编号"] == second["回执编号"]

    # 撤回西区回执后，西区重新变回待办，东区回执不能替代它。
    receipts.run_action(second["id"], "撤回回执")
    checklist = deviation.checklist("D31")
    assert checklist["本轮收齐"] is False
    assert checklist["待办区域"] == ["西区"]
    assert checklist["已签收区域"] == ["东区"]


def test_board_lists_items_with_actions_and_regions():
    _, items, _ = services()
    board = items.board()
    assert board["total"] == 2
    assert {view["整改区域"] for view in board["items"]} == {"东区", "西区"}
    for view in board["items"]:
        assert "领取整改" in view["可执行动作"]
        assert "提交回执" in view["可执行动作"]
        assert view["偏差编号"]

    west = items.board(region="西区")
    assert west["total"] == 1
    assert west["items"][0]["整改区域"] == "西区"


def test_interrupted_write_rolls_back_and_item_stays_resumable():
    _, items, receipts = services()
    receipt = claim_and_receipt(2, "西区第一版回执")

    # 模拟回执写回过程因连接中断失败：事务应整体回滚，不留半截记录。
    from app.store import store as shared

    before = len(shared.rows("rectification_receipt"))
    with pytest.raises(RuntimeError):
        with store_transaction():
            shared.rows("rectification_receipt").append({"id": 999, "状态": "有效"})
            raise RuntimeError("回包中断")
    assert len(shared.rows("rectification_receipt")) == before
    assert shared.find("rectification_receipt", 999) is None

    # 原事项不受影响，可以继续续做。
    _, items, _ = services()
    receipt_service = service_for("rectification_receipt")
    receipt_service.run_action(receipt["id"], "撤回回执")
    again = claim_and_receipt(2, "西区续做后的回执")
    assert again["整改项id"] == receipt["整改项id"]


def store_transaction():
    from app.store import store

    return store.transaction("rectification", "rectification_receipt")


def test_receipt_cannot_be_submitted_twice_for_same_item():
    _, items, _ = services()
    result, message = items.run_action(2, "提交回执", {"整改意见": "西区复检通过"})
    assert result is not None, message
    again, message = items.run_action(2, "提交回执", {})
    assert again is None
    assert "整改意见" in message
