"""整改事项领域服务：每条偏差按区域拆成独立整改项，回执逐项签收。

一个整改项只对应一个区域、一份有效回执；某区回执迟到或中断，不影响另一区
继续办理自己的事项。重复偏差合并后，原单号下的整改项指向有效偏差。
"""
from __future__ import annotations

from typing import Any

from app.services import rect_ledger as ledger
from app.services.base import ACTION_VALUES, BaseModuleService
from app.store import store


class RectificationService(BaseModuleService):
    MODULE = ledger.ITEM
    ENTITY = "整改事项"
    OPERATION_TERM = "整改确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["偏差单号", "整改区域", "整改要求", "整改期限", "负责人", "附注"]
    REQUIRED_FIELDS = ["偏差单号", "整改区域", "整改要求"]
    STATUS_ORDER = ["待整改", "整改中", "待签收", "已签收", "已撤回", "已合并"]
    ACTION_RULES = {
        "领取整改": "整改中",
        "恢复整改": "整改中",
        "提交回执": "待签收",
        "签收回执": "已签收",
        "办结整改": "已签收",
        "撤回整改": "已撤回",
        "合并整改": "已合并",
    }
    NEGATIVE_ACTIONS = ["撤回整改"]

    # ---------------------------------------------------------------- 看板
    def board(
        self,
        *,
        region: str | None = None,
        status: str | None = None,
        item_id: int | None = None,
        keyword: str | None = None,
        pending_only: bool = False,
    ) -> dict[str, Any]:
        return ledger.board(
            region=region, status=status, item_id=item_id,
            keyword=keyword, pending_only=pending_only)

    # ---------------------------------------------------------------- 登记
    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        region = ledger.pick(values, ledger.REGION_KEYS)
        number = ledger.pick(values, ledger.NUMBER_KEYS)
        request = str(values.get("整改要求") or "").strip()
        missing = []
        if not number:
            missing.append("偏差单号")
        if not region:
            missing.append("整改区域")
        if not request:
            missing.append("整改要求")
        if missing:
            return None, missing
        if ledger.find_deviation(number) is None:
            return None, [f"偏差 {number}"]
        with store.transaction(self.MODULE, ledger.DEVIATION, ledger.RECEIPT):
            entry = self._create_entry({
                **{field: values.get(field) for field in self.LIST_FIELDS},
                "偏差单号": number,
                "整改区域": region,
                "整改要求": request,
                "原偏差单号": ledger.pick(values, ledger.DUPLICATE_KEYS) or None,
            })
            # 清单回写必须和登记在同一个事务里，否则只是改了内存副本。
            ledger.sync_checklist(ledger.target_number(number) or number)
        return entry, []

    def _create_entry(self, values: dict[str, Any]):
        entry, missing = super()._create_entry(values)
        if entry:
            owner = ledger.find_deviation(entry.get("偏差单号"))
            entry["归属单号"] = (
                ledger.registration_number(owner) or entry.get("偏差单号"))
            entry["偏差单号"] = ledger.item_target(entry) or entry.get("偏差单号")
            entry["登记区域"] = entry.get("整改区域")
            entry["合并状态"] = None
            self._sync_deviation(entry)
        return entry, missing

    @staticmethod
    def _sync_deviation(entry: dict[str, Any]) -> None:
        deviation = ledger.target_of(ledger.find_deviation(entry.get("偏差单号")))
        if deviation is None:
            return
        region = entry.get("整改区域")
        requests = deviation.setdefault("整改区域明细", {})
        requests[region] = {
            "整改要求": entry.get("整改要求"),
            "整改期限": entry.get("整改期限"),
            "负责人": entry.get("负责人"),
            "整改项id": entry.get("id"),
        }
        if deviation.get("整改区域") is None:
            deviation["整改区域"] = list(requests)

    # ---------------------------------------------------------------- 动作
    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if entry.get("status") == "已撤回":
            return None, f"整改事项已完成处置，不能再执行「{action}」"
        if entry.get("status") == "已合并" and action not in ("提交回执", "签收回执"):
            return None, f"整改事项已并入有效偏差，不能再执行「{action}」"

        if action in ("领取整改", "恢复整改"):
            return self._claim(entry, action)
        if action == "提交回执":
            return self._submit_receipt(entry)
        if action == "签收回执":
            return self._sign_receipt(entry)
        if action == "办结整改":
            return self._close_item(entry)
        if action == "合并整改":
            return self._merge_item(entry)
        return super()._run_action(entry_id, action)

    def _claim(self, entry: dict[str, Any], action: str):
        inspector = ledger.pick(ACTION_VALUES.get(), ledger.INSPECTOR_KEYS)
        if action == "领取整改" and entry.get("status") != "待整改":
            return None, f"整改事项当前为{entry.get('status')}，无需领取"
        if action == "恢复整改" and entry.get("status") not in ("整改中", "待签收"):
            return None, f"整改事项当前为{entry.get('status')}，不能恢复整改"
        entry["status"] = "整改中"
        entry["pending"] = True
        entry["abnormal"] = False
        if inspector:
            entry["领取人"] = inspector
        entry["恢复次数"] = int(entry.get("恢复次数") or 0) + (1 if action == "恢复整改" else 0)
        self._touch(entry)
        return entry, f"{self.ENTITY}已{action}"

    def _submit_receipt(self, entry: dict[str, Any]):
        values = ACTION_VALUES.get() or {}
        opinion = ledger.pick(values, ledger.OPINION_KEYS) or str(
            values.get("opinion") or "").strip()
        inspector = ledger.pick(values, ledger.INSPECTOR_KEYS) or entry.get("领取人") or entry.get("负责人")
        if entry.get("status") in ("待签收", "已签收") and not opinion:
            return None, "整改意见已提交，如需补充请填写新的整改意见"
        if not opinion:
            receipt = ledger.latest_receipt_for_item(int(entry.get("id") or 0))
            if receipt:
                return None, "整改意见已提交，如需补充请填写新的整改意见"
            return None, "请填写整改意见"
        receipt_service = self._receipt_service()
        receipt = receipt_service.add_entry({
            "偏差单号": entry.get("偏差单号"),
            "整改项id": entry.get("id"),
            "区域": entry.get("整改区域"),
            "整改意见": opinion,
            "巡检人": inspector,
            "原偏差单号": entry.get("原偏差单号"),
            "回执序号": self._receipt_round(entry),
        })
        entry["status"] = "待签收"
        entry["pending"] = True
        entry["整改意见"] = opinion
        entry["最新回执id"] = receipt.get("id")
        entry["回执编号"] = receipt.get("回执编号")
        self._touch(entry)
        ledger.sync_checklist(entry.get("偏差单号"))
        return entry, f"{self.ENTITY}回执已提交，等待签收"

    @staticmethod
    def _receipt_round(entry: dict[str, Any]) -> int:
        existing = [
            receipt for receipt in store.rows(ledger.RECEIPT)
            if int(receipt.get("整改项id") or 0) == int(entry.get("id") or 0)
            and receipt.get("状态") == "有效"
        ]
        return len(existing) + 1

    def _sign_receipt(self, entry: dict[str, Any]):
        receipt = ledger.latest_receipt_for_item(int(entry.get("id") or 0))
        if receipt is None or receipt.get("状态") != "有效":
            return None, "没有待签收的有效回执"
        if receipt.get("签收状态") == "已签收" and entry.get("status") == "已签收":
            return None, "回执已签收，不能重复签收"
        receipt["签收状态"] = "已签收"
        receipt["status"] = "有效"
        entry["status"] = "已签收"
        entry["pending"] = False
        entry["签收状态"] = "已签收"
        self._touch(entry)
        ledger.sync_checklist(entry.get("偏差单号"))
        return entry, f"{self.ENTITY}回执已签收"

    def _close_item(self, entry: dict[str, Any]):
        receipt = ledger.latest_receipt_for_item(int(entry.get("id") or 0))
        if receipt is None or str(receipt.get("状态")) != "有效":
            return None, "没有待签收的有效回执"
        if receipt.get("签收状态") != "已签收":
            receipt["签收状态"] = "已签收"
        entry["status"] = "已签收"
        entry["pending"] = False
        entry["签收状态"] = "已签收"
        self._touch(entry)
        ledger.sync_checklist(entry.get("偏差单号"))
        return entry, f"{self.ENTITY}已办结"

    def _merge_item(self, entry: dict[str, Any]):
        effective = ledger.target_number(entry.get("原偏差单号") or entry.get("偏差单号"))
        if not effective:
            return None, "缺少可合并的有效偏差"
        if effective == ledger.target_number(entry.get("偏差单号")):
            return None, "整改事项已指向该有效偏差，无需合并"
        source_number = ledger.number_of_deviation(ledger.find_deviation(entry.get("原偏差单号")))
        entry["偏差单号"] = effective
        entry["status"] = "已合并"
        entry["pending"] = False
        entry["合并状态"] = "并入"
        entry["合并到"] = effective
        entry["原有效单号"] = source_number
        # 已提交但未签收的回执随事项并入有效偏差，仍然算本区已交回执。
        for receipt in store.rows(ledger.RECEIPT):
            if int(receipt.get("整改项id") or 0) == int(entry.get("id") or 0):
                receipt["偏差单号"] = effective
                receipt["原偏差单号"] = source_number
                receipt["合并状态"] = "并入"
                receipt["合并到"] = effective
        self._touch(entry)
        ledger.sync_checklist(effective)
        return entry, f"{self.ENTITY}已并入偏差 {effective}"

    @staticmethod
    def _touch(entry: dict[str, Any]) -> None:
        entry["updated"] = int(entry.get("updated") or 0) + 1

    @staticmethod
    def _receipt_service():
        from app.services.receipt import ReceiptService

        return ReceiptService()

    # 偏差服务里的"偏差确认"需要核对整改事项时也走同一份账。
    def open_items(self, number: Any) -> list[dict[str, Any]]:
        target = ledger.target_number(number)
        return ledger.active_items(target) if target else []
