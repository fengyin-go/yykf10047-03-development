"""偏差记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

偏差记录额外承载整改清单：整改事项按区域拆分，回执签收后由 rect_ledger
汇总回写"整改清单"和"本轮收齐"，偏差页据此核对两个区域是否都已办妥。
"""
from __future__ import annotations

from typing import Any

from app.services import rect_ledger as ledger
from app.services.base import ACTION_VALUES, BaseModuleService
from app.store import store


class DeviationService(BaseModuleService):
    MODULE = "deviation"
    ENTITY = "偏差记录"
    OPERATION_TERM = "偏差确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["偏差描述", "发现时间", "影响评估", "纠正措施", "负责人", "附注"]
    REQUIRED_FIELDS = ["偏差描述", "发现时间", "影响评估"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回", "已合并"]
    ACTION_RULES = {
        "偏差确认": "已确认",
        "提交确认": "待确认",
        "撤回记录": "已撤回",
        "合并重复偏差": "已合并",
    }
    NEGATIVE_ACTIONS = ["撤回记录"]

    # ---------------------------------------------------------------- 查询
    def checklist(self, number: Any) -> dict[str, Any] | None:
        """偏差页的整改清单：两个区域各自对应的整改项与回执。"""
        if ledger.find_deviation(number) is None:
            return None
        target = ledger.target_number(number)
        return ledger.checklist(target) if target else None

    def lookup(self, number: Any) -> dict[str, Any] | None:
        """凭原单号（含重复登记号）查登记来源、合并去向与已有回执。"""
        return ledger.lookup(number)

    def board(self) -> dict[str, Any]:
        """偏差页核对视图：每条偏差两区是否都已办妥。"""
        return ledger.deviation_board()

    # ---------------------------------------------------------------- 登记
    def _create_entry(self, values: dict[str, Any]):
        entry, missing = super()._create_entry(values)
        if entry is None:
            return entry, missing
        number = str(values.get("偏差编号") or "").strip()
        entry["偏差编号"] = number or f"D{entry['id']}"
        entry["登记来源"] = values.get("登记来源") or "偏差登记"
        source = str(values.get("原偏差单号") or "").strip()
        if source:
            entry["原偏差单号"] = source
            entry["合并状态"] = "重复登记"
        declared = values.get("整改区域")
        if isinstance(declared, str):
            entry["整改区域"] = [
                part.strip()
                for part in declared.replace("，", ",").replace("、", ",").split(",")
                if part.strip()
            ]
        elif isinstance(declared, (list, tuple)):
            entry["整改区域"] = [str(part).strip() for part in declared if str(part).strip()]
        else:
            entry["整改区域"] = None
        return entry, missing

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.transaction(self.MODULE, ledger.ITEM, ledger.RECEIPT):
            entry, missing = self._create_entry(values)
            if entry is not None:
                ledger.sync_checklist(entry.get("偏差编号"))
        return entry, missing

    # ---------------------------------------------------------------- 动作
    def run_action(self, entry_id: int, action: str, values: dict[str, Any] | None = None):
        token = ACTION_VALUES.set(values or {})
        try:
            with store.transaction(self.MODULE, ledger.ITEM, ledger.RECEIPT):
                return self._run_action(entry_id, action)
        finally:
            ACTION_VALUES.reset(token)

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        if action == "合并重复偏差":
            return self._merge(entry)
        if action == "偏差确认":
            effective = ledger.target_of(entry) or entry
            pending_regions = [
                region["区域"]
                for region in (self.checklist(effective.get("偏差编号")) or {}).get("分区", [])
                if not region.get("办妥")
            ]
            if pending_regions:
                return None, f"整改尚未收齐：{'、'.join(pending_regions)}未办妥"
            result, message = super()._run_action(entry_id, action)
        else:
            result, message = super()._run_action(entry_id, action)
        if result is not None:
            ledger.sync_checklist(result.get("偏差编号"))
        return result, message

    def _merge(self, entry: dict[str, Any]):
        values = ACTION_VALUES.get() or {}
        duplicate_number = ledger.pick(values, ledger.DUPLICATE_KEYS)
        if not duplicate_number:
            return None, "请填写要合并的重复偏差单号"
        duplicate = ledger.find_deviation(duplicate_number)
        if duplicate is None:
            return None, f"重复偏差 {duplicate_number} 不存在或已归档"
        # 原单号优先取登记号：重复登记可能沿用了与有效偏差相同的编号。
        source_number = ledger.registration_number(duplicate) or ledger.number_of_deviation(duplicate)
        target_row = ledger.target_of(entry) or entry
        target_number = ledger.number_of_deviation(target_row)
        if duplicate.get("合并到") and ledger.target_of(duplicate) is target_row:
            return None, f"偏差 {source_number} 已在 {target_number} 名下，无需重复合并"
        if duplicate is target_row:
            return None, "不能把偏差合并到自己"
        if duplicate.get("status") in ("已撤回", "已合并"):
            return None, f"重复偏差 {source_number} 已{duplicate.get('status')}，不能再合并"

        target_number = ledger.number_of_deviation(target_row)
        duplicate["合并到"] = target_number
        duplicate["status"] = "已合并"
        duplicate["pending"] = False
        duplicate["合并状态"] = "已并入"
        target_row["合并状态"] = "有效偏差"
        duplicates = target_row.setdefault("重复偏差", [])
        if source_number not in duplicates:
            duplicates.append(source_number)
        merge_logs = target_row.setdefault("合并记录", [])

        log = {
            "id": max((int(row.get("id") or 0) for row in ledger.merge_logs()), default=0) + 1,
            "原单号": source_number,
            "目标单号": target_number,
            "原登记来源": duplicate.get("登记来源") or "偏差登记",
            "原偏差描述": duplicate.get("偏差描述"),
            "合并人": ledger.pick(values, ledger.INSPECTOR_KEYS) or target_row.get("负责人"),
        }
        ledger.merge_logs().append(log)
        merge_logs.append(log.copy())

        # 原重复偏差下的整改项改指有效偏差；两区各有自己的事项，不能互相顶替。
        # 事项原本就可能登记在同一个编号上，按"属于哪条记录"而不是按编号判断。
        for item in store.rows(ledger.ITEM):
            owner = ledger.item_owner(item)
            if owner is not duplicate:
                continue
            item["偏差单号"] = target_number
            item.setdefault("原偏差单号", source_number)
            item["合并状态"] = item.get("合并状态") or "同号并入"
            item.setdefault("合并到", target_number)
        # 回执同样按归属判断：只有挂在重复登记上的意见才打上原单号，仍可凭旧号找回。
        for receipt in store.rows(ledger.RECEIPT):
            receipt_owner = ledger.find_deviation(receipt.get("偏差单号"))
            if receipt_owner is not duplicate and str(receipt.get("原偏差单号") or "") != source_number:
                continue
            receipt["原偏差单号"] = source_number
            receipt["合并状态"] = "并入"
            receipt["合并到"] = target_number
            if receipt.get("状态") == "有效":
                receipt["偏差单号"] = target_number
        ledger.sync_checklist(target_number)
        return entry, f"{self.ENTITY}已合并重复偏差 {source_number} 到 {target_number}"
