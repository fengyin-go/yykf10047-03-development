"""整回执领域服务：巡检人员对某个区域整改事项的回执，按回执编号逐份登记。

回执与整改项一一对应：同一区域只保留最新一份有效回执，旧回执标记为"已被替代"，
既保留了迟到、重提的痕迹，也不会让一份回执同时计入两个区域。
"""
from __future__ import annotations

from typing import Any

from app.services import rect_ledger as ledger
from app.services.base import ACTION_VALUES, BaseModuleService
from app.store import store


class ReceiptService(BaseModuleService):
    MODULE = ledger.RECEIPT
    ENTITY = "整改回执"
    OPERATION_TERM = "回执签收"
    ACTION_HOLD = None
    LIST_FIELDS = ["回执编号", "偏差单号", "整改区域", "整改意见", "巡检人", "签收状态"]
    REQUIRED_FIELDS = ["偏差单号", "整改区域", "整改意见"]
    STATUS_ORDER = ["已提交", "已签收", "已撤回", "已被替代"]
    ACTION_RULES = {"签收回执": "已签收", "撤回回执": "已撤回", "替代回执": "已被替代"}
    NEGATIVE_ACTIONS = ["撤回回执"]

    # ---------------------------------------------------------------- 回执写入
    def _create_entry(self, values: dict[str, Any]):
        region = ledger.pick(values, ledger.REGION_KEYS)
        number = ledger.pick(values, ledger.NUMBER_KEYS)
        opinion = ledger.pick(values, ledger.OPINION_KEYS)
        source_number = ledger.pick(values, ledger.DUPLICATE_KEYS) or None
        missing = []
        if not number:
            missing.append("偏差单号")
        if not region:
            missing.append("整改区域")
        if not opinion:
            missing.append("整改意见")
        if missing:
            return None, missing
        if ledger.find_deviation(number) is None:
            return None, [f"偏差 {number}"]
        target = ledger.target_number(number)

        item_id = int(values.get("整改项id") or 0)
        item = store.find(ledger.ITEM, item_id) if item_id else None
        if item is None:
            item = self._item_for(target, region)
        entry = {
            "id": max((int(row.get("id") or 0) for row in store.rows(self.MODULE)), default=0) + 1,
            "status": "有效",
            "pending": False,
            "abnormal": False,
        }
        code = self._next_code(target, region)
        store.rows(self.MODULE).append(entry)

        entry["偏差单号"] = target
        owner = ledger.item_owner(item) if item is not None else None
        owner_number = ledger.registration_number(owner) if owner else None
        if owner_number and owner_number != target and source_number is None:
            source_number = owner_number
        entry["原偏差单号"] = source_number
        entry["整改项id"] = item.get("id") if item else None
        entry["区域"] = region
        entry["整改意见"] = opinion
        entry["巡检人"] = ledger.pick(values, ledger.INSPECTOR_KEYS) or (
            (item or {}).get("领取人") or (item or {}).get("负责人") or "")
        entry["回执编号"] = code
        entry["签收状态"] = "已提交"
        entry["状态"] = "有效"
        entry["合并状态"] = None
        # 同一区域重提时旧回执不再计入，但保留证据，便于核对迟到与中断恢复。
        for other in store.rows(self.MODULE):
            if other.get("id") == entry.get("id"):
                continue
            if (
                other.get("状态") == "有效"
                and ledger.receipt_target(other) == target
                and str(other.get("区域") or "") == region
            ):
                other["状态"] = "已被替代"
                other["替代说明"] = f"由 {entry['回执编号']} 替代"
        if item is not None:
            item["最新回执id"] = entry.get("id")
        return entry, []

    def _item_for(self, target: str | None, region: str) -> dict[str, Any] | None:
        candidates = [
            item for item in ledger.active_items(target or "")
            if str(item.get("区域") or "") == region
        ]
        return max(candidates, key=lambda row: int(row.get("id") or 0), default=None)

    @staticmethod
    def _next_code(target: str, region: str) -> str:
        rows = store.rows(ledger.RECEIPT)
        sequence = sum(
            1 for row in rows
            if ledger.receipt_target(row) == target and str(row.get("区域") or "") == region
        ) + 1
        return f"{target}-{region}-R{sequence}"

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.transaction(self.MODULE, ledger.ITEM, ledger.DEVIATION):
            entry, missing = self._create_entry(values)
            if entry is not None:
                ledger.sync_checklist(entry.get("偏差单号"))
        return entry, missing

    # ---------------------------------------------------------------- 动作
    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if entry.get("状态") != "有效":
            return None, f"回执已{entry.get('状态')}，不能再执行「{action}」"
        if action == "签收回执":
            if entry.get("签收状态") == "已签收":
                return None, "回执已签收，不能重复签收"
            entry["签收状态"] = "已签收"
            self._sync_item(entry)
        elif action == "撤回回执":
            entry["状态"] = "已撤回"
            entry["签收状态"] = "已撤回"
            entry["abnormal"] = True
            self._reopen_item(entry)
        else:
            return super()._run_action(entry_id, action)

        item = store.find(ledger.ITEM, int(entry.get("整改项id") or 0))
        if item is not None:
            item["pending"] = item.get("status") != "已签收"
        entry["pending"] = False
        ledger.sync_checklist(entry.get("偏差单号"))
        return entry, f"{self.ENTITY}已{action}"

    def run_action(self, entry_id: int, action: str, values: dict[str, Any] | None = None):
        with store.transaction(self.MODULE, ledger.ITEM, ledger.DEVIATION):
            token = ACTION_VALUES.set(values or {})
            try:
                return self._run_action(entry_id, action)
            finally:
                ACTION_VALUES.reset(token)

    @staticmethod
    def _item_of(receipt: dict[str, Any]) -> dict[str, Any] | None:
        item = store.find(ledger.ITEM, int(receipt.get("整改项id") or 0))
        if item is None or item.get("status") in ("已撤回", "已合并"):
            return None
        return item

    def _sync_item(self, receipt: dict[str, Any]) -> None:
        """签收回执：整改事项转为已签收，等待偏差页核对。"""
        item = self._item_of(receipt)
        if item is None:
            return
        item["status"] = "已签收"
        item["pending"] = False
        item["签收状态"] = "已签收"

    def _reopen_item(self, receipt: dict[str, Any]) -> None:
        """回执被撤回/中断：原整改事项退回"整改中"，可以继续续做。"""
        item = self._item_of(receipt)
        if item is None:
            return
        item["status"] = "整改中"
        item["pending"] = True
        item["签收状态"] = "未签收"
        item["恢复次数"] = int(item.get("恢复次数") or 0) + 1
