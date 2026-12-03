"""安全巡检领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SafetyService(BaseModuleService):
    MODULE = "safety"
    ENTITY = "安全巡检"
    OPERATION_TERM = "巡检确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["巡检日期", "巡检区域", "隐患描述", "整改期限", "负责人", "附注"]
    REQUIRED_FIELDS = ["巡检日期", "巡检区域", "隐患描述"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"巡检确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def board(
        self,
        *,
        region: str | None = None,
        status: str | None = None,
        item_id: int | None = None,
        keyword: str | None = None,
        pending_only: bool = False,
    ):
        """巡检人员看到的整改责任看板与偏差页共用同一份整改账。"""
        from app.services.rect_ledger import board

        return board(
            region=region, status=status, item_id=item_id,
            keyword=keyword, pending_only=pending_only)
