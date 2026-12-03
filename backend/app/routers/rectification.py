"""整改责任看板与偏差整改清单路由：动作接口统一返回 {ok, message}。

路径固定写在 /api/{module} 动态路由之前注册，避免 "board" 被当作记录 id。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionPayload, ActionResult
from app.services import rect_ledger as ledger
from app.services import service_for

router = APIRouter(prefix="/api", tags=["整改看板"])


def _service(module: str, *fallback: str):
    for key in (module, *fallback):
        service = service_for(key)
        if service is not None:
            return service
    raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")


@router.get("/{module}/board", response_model=dict)
def module_board(
    module: str,
    region: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    actionable: bool = Query(default=False),
) -> dict[str, Any]:
    """按整改项展示待办；安全巡检人员从看板领取整改事项并填回执。

    /api/safety/board 与 /api/rectification/board 是同一份整改账。
    """
    if module not in ("rectification", "safety"):
        raise HTTPException(status_code=404, detail=f"模块 {module} 没有整改责任看板")
    return _service(module).board(
        region=region, status=status, keyword=keyword, pending_only=actionable)


@router.get("/safety/rectification-board", response_model=dict)
def safety_rectification_board(
    region: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    actionable: bool = Query(default=False),
) -> dict[str, Any]:
    """安全巡检视角的整改责任看板，与 /rectification/board 共用同一份账。"""
    return _service("safety").board(
        region=region, status=status, keyword=keyword, pending_only=actionable)


@router.get("/deviation/rectification/board", response_model=dict)
def deviation_board() -> dict[str, Any]:
    """偏差页核对视图：每条有效偏差两区是否都已办妥。"""
    return _service("deviation").board()


@router.get("/deviation/lookup", response_model=dict)
def deviation_lookup(number: str = Query(..., min_length=1)) -> dict[str, Any]:
    """凭原单号（含重复登记号）查登记来源、合并记录和已有回执。"""
    data = _service("deviation").lookup(number)
    if data is None:
        raise HTTPException(status_code=404, detail=f"偏差 {number} 不存在或已归档")
    return data


@router.get("/deviation/merges", response_model=list)
def deviation_merges() -> list[dict[str, Any]]:
    """所有重复偏差的合并记录，便于按旧号追溯登记来源。"""
    return ledger.merge_logs()


@router.get("/deviation/{entry_id}/checklist", response_model=dict)
def deviation_checklist(entry_id: int) -> dict[str, Any]:
    """偏差页的整改清单：两个区域各自对应的整改项与回执。"""
    service = _service("deviation")
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"偏差记录 {entry_id} 不存在或已归档")
    data = service.checklist(entry.get("偏差编号") or entry_id)
    if data is None:
        raise HTTPException(status_code=404, detail=f"偏差记录 {entry_id} 没有整改清单")
    return data


@router.post("/rectification/items/{entry_id}/receipt", response_model=ActionResult)
def submit_receipt(entry_id: int, payload: ActionPayload) -> ActionResult:
    """巡检人员办理回执：填写整改意见，结果立即同步到偏差整改清单。"""
    service = _service("rectification")
    action = payload.action.strip() or "提交回执"
    entry, message = service.run_action(entry_id, action, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/deviation/merges", response_model=ActionResult)
def merge_duplicate(payload: ActionPayload) -> ActionResult:
    """合并重复偏差：表单里带 偏差编号 / 重复单号，合并后仍按原单号找回已签意见。"""
    number = ledger.pick(payload.values, ledger.NUMBER_KEYS)
    entry_id = payload.values.get("偏差id") or payload.values.get("id")
    service = _service("deviation")
    if entry_id:
        entry, message = service.run_action(int(entry_id), "合并重复偏差", payload.values)
    elif number:
        target = ledger.find_deviation(number)
        if target is None:
            raise HTTPException(status_code=404, detail=f"偏差 {number} 不存在或已归档")
        entry, message = service.run_action(int(target["id"]), "合并重复偏差", payload.values)
    else:
        return ActionResult(ok=False, message="请提供偏差编号或偏差id")
    return ActionResult(ok=entry is not None, message=message, entry=entry)
