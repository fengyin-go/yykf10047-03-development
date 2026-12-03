"""偏差整改账务：偏差单号解析、重复偏差合并映射、整改项与回执的清单汇总。

这里的函数都只操作 store 里的记录，不开启写事务；调用方负责用
``store.transaction`` 把参与改写的模块串在同一个事务里。
"""
from __future__ import annotations

from typing import Any, Iterable

from app.store import store

DEVIATION = "deviation"
ITEM = "rectification"
RECEIPT = "rectification_receipt"
MERGE = "deviation_merge"

MERGED_STATUS = "已合并"
RETIRED_STATUSES = ("已撤回", "已合并")
DEFAULT_REGIONS = ("东区", "西区")

# 区域字段与回执意见可能来自不同调用方，统一从这些别名里取第一个有值的。
REGION_KEYS = ("区域", "整改区域", "所属区域", "area", "region")
NUMBER_KEYS = ("偏差单号", "偏差编号", "偏差号", "单号", "number", "deviation")
OPINION_KEYS = ("整改意见", "回执意见", "意见", "回执内容", "opinion", "comment")
INSPECTOR_KEYS = ("巡检人", "安全巡检人员", "检查人", "领取人", "inspector", "operator")
DUPLICATE_KEYS = ("重复单号", "重复偏差单号", "重复偏差编号", "旧单号", "duplicate", "duplicate_number")


def pick(values: dict[str, Any] | None, keys: Iterable[str]) -> str:
    for key in keys:
        value = (values or {}).get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def number_of_deviation(row: dict[str, Any] | None) -> str | None:
    if not row:
        return None
    value = str(row.get("偏差编号") or "").strip()
    return value or f"D{row.get('id')}"


def registration_number(row: dict[str, Any] | None) -> str | None:
    """记录登记时使用的单号；与有效单号分开，重复登记仍保留自己的号。"""
    if not row:
        return None
    return str(row.get("登记编号") or row.get("偏差编号") or "").strip() or None


def find_deviation(number: Any) -> dict[str, Any] | None:
    """按偏差编号或记录 id 找偏差；"D31"、"31" 都指向同一条。"""
    text = str(number or "").strip()
    if not text:
        return None
    rows = store.rows(DEVIATION)
    for row in rows:
        if number_of_deviation(row) == text or registration_number(row) == text:
            return row
    if text.isdigit():
        return next((row for row in rows if str(row.get("id") or "") == text), None)
    folded = text.casefold()
    return next(
        (row for row in rows
         if str(number_of_deviation(row) or "").casefold() == folded
         or str(registration_number(row) or "").casefold() == folded),
        None,
    )


def target_of(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """沿"合并到"指针还原有效偏差，遇到坏链时停在最后一条有效记录。

    尚未正式合并、但已标注原单号的重复登记，核对时同样归到原单号名下。
    """
    seen: set[int] = set()
    current = row
    while current is not None:
        following = None
        if current.get("合并到"):
            following = find_deviation(current.get("合并到"))
        elif current.get("合并状态") == "重复登记" and current.get("原偏差单号"):
            following = find_deviation(current.get("原偏差单号"))
            if following is not None and following is current:
                following = None
        if following is None:
            break
        marker = id(current)
        if marker in seen or id(following) in seen:
            break
        seen.add(marker)
        current = following
    return current


def target_number(number: Any) -> str | None:
    row = find_deviation(number)
    if row is None:
        text = str(number or "").strip()
        return text or None
    return number_of_deviation(target_of(row))


def resolved_number(number: Any) -> str | None:
    return target_number(number)


def merge_logs() -> list[dict[str, Any]]:
    return store.rows(MERGE)


def logs_for_target(target: str) -> list[dict[str, Any]]:
    return [
        dict(log) for log in merge_logs()
        if resolved_number(log.get("原单号")) == target or log.get("目标单号") == target
    ]


def item_owner(item: dict[str, Any] | None) -> dict[str, Any] | None:
    """整改项当初登记在哪条偏差记录上（可能是一张待合并的重复登记）。"""
    if not item:
        return None
    owner = find_deviation(item.get("归属单号"))
    if owner is None:
        owner = find_deviation(item.get("偏差单号"))
    return owner


def item_target(item: dict[str, Any] | None) -> str | None:
    """整改项归属的有效偏差。

    事项可能登记在重复偏差的号上（东区先领、西区后来才发现是同一条），
    只要该重复登记已经标注原单号，就按原单号归口；正式合并后按合并指针走。
    """
    if not item:
        return None
    owner = item_owner(item)
    target = target_number(owner.get("偏差编号") if owner else item.get("偏差单号"))
    if owner is not None and owner.get("合并状态") == "重复登记" and owner.get("原偏差单号"):
        return target_number(owner.get("原偏差单号")) or target
    return target


def receipt_target(receipt: dict[str, Any] | None) -> str | None:
    if not receipt:
        return None
    return target_number(receipt.get("偏差单号"))


def items_for_target(target: str) -> list[dict[str, Any]]:
    return [
        item for item in store.rows(ITEM)
        if item_target(item) == target and item.get("status") not in RETIRED_STATUSES
    ]


def active_items(target: str) -> list[dict[str, Any]]:
    return [
        item for item in items_for_target(target)
        if item.get("status") not in RETIRED_STATUSES
    ]


def receipts_for_target(target: str) -> list[dict[str, Any]]:
    return [
        receipt for receipt in store.rows(RECEIPT)
        if receipt_target(receipt) == target
    ]


def required_regions(target: str) -> list[str]:
    """本轮要收齐的区域。

    偏差上显式登记了整改区域就按显式值；否则按现有整改项推断，且当所有
    整改项都落在东区/西区时，仍要求两个区域都交回执——只补一个区不算收齐。
    """
    deviation = find_deviation(target)
    declared = (deviation or {}).get("整改区域")
    if isinstance(declared, str):
        declared_regions = [
            part.strip() for part in declared.replace("，", ",").replace("、", ",").split(",")
            if part.strip()
        ]
    elif isinstance(declared, (list, tuple)):
        declared_regions = [str(part).strip() for part in declared if str(part).strip()]
    else:
        declared_regions = []

    item_regions = [
        str(item.get("整改区域") or item.get("区域") or "").strip()
        for item in active_items(target)
    ]
    item_regions = [region for region in item_regions if region]
    if declared_regions:
        regions = list(dict.fromkeys(declared_regions + item_regions))
    elif item_regions:
        if set(item_regions).issubset(set(DEFAULT_REGIONS)):
            regions = [region for region in DEFAULT_REGIONS if region in item_regions]
            regions = list(dict.fromkeys(regions + list(DEFAULT_REGIONS)))
        else:
            regions = list(dict.fromkeys(item_regions))
    else:
        regions = []
    return regions


def latest_receipt_for_item(item_id: int) -> dict[str, Any] | None:
    """整改项最新一份有效回执；被撤回/替代的重提记录仍可凭原项恢复。"""
    matches = [
        receipt for receipt in store.rows(RECEIPT)
        if int(receipt.get("整改项id") or 0) == item_id
    ]
    effective = [row for row in matches if row.get("状态") == "有效"]
    picked = max(effective or matches, key=lambda row: int(row.get("id") or 0), default=None)
    return picked


def _copy(row: dict[str, Any]) -> dict[str, Any]:
    return dict(row)


def _item_view(item: dict[str, Any]) -> dict[str, Any]:
    view = _copy(item)
    view["区域"] = item.get("整改区域")
    view["有效偏差单号"] = item_target(item)
    receipt = latest_receipt_for_item(int(item.get("id") or 0))
    if receipt:
        view["回执编号"] = receipt.get("回执编号")
        view["巡检人"] = receipt.get("巡检人")
        view["整改意见"] = receipt.get("整改意见")
        view["签收状态"] = receipt.get("签收状态")
        view["回执状态"] = receipt.get("状态")
    merge_state = item.get("合并状态")
    if merge_state == "并入":
        view["可执行动作"] = ["查看并入回执"]
    else:
        view["可执行动作"] = {
            "待整改": ["领取整改", "提交回执"],
            "整改中": ["提交回执", "恢复整改"],
            "待签收": ["签收回执", "提交回执", "恢复整改"],
            "已签收": ["查看回执"],
        }.get(str(item.get("status")), [])
    return view


def checklist(target: str) -> dict[str, Any]:
    """汇总某条有效偏差的整改项、回执和分区收齐情况（只读）。

    只统计指向有效偏差、仍然有效的事项；已合并退场的重复事项留在历史里。
    """
    deviation = target_of(find_deviation(target))
    effective = number_of_deviation(deviation) or target
    items = [
        item for item in store.rows(ITEM)
        if item_target(item) == effective
        and item.get("status") not in RETIRED_STATUSES
    ]
    receipts = receipts_for_target(effective)
    regions = required_regions(effective)

    receipt_views: list[dict[str, Any]] = []
    region_state: list[dict[str, Any]] = []
    counted_ids: set[int] = set()
    for region in regions:
        candidates = [
            receipt for receipt in receipts
            if receipt.get("状态") == "有效" and str(receipt.get("区域") or "") == region
        ]
        chosen = max(candidates, key=lambda row: int(row.get("id") or 0), default=None)
        signed = [
            receipt for receipt in candidates
            if receipt.get("签收状态") == "已签收"
        ]
        if chosen is not None:
            counted_ids.add(int(chosen.get("id") or 0))
        latest_signed = max(signed, key=lambda row: int(row.get("id") or 0), default=None)
        region_state.append({
            "区域": region,
            "整改项id": (chosen or {}).get("整改项id"),
            "回执编号": (chosen or {}).get("回执编号"),
            "巡检人": (chosen or {}).get("巡检人"),
            "整改意见": (chosen or {}).get("整改意见"),
            "签收状态": (latest_signed or chosen or {}).get("签收状态") or "未签收",
            "办妥": chosen is not None,
            "已签收": latest_signed is not None,
        })

    for receipt in receipts:
        view = _copy(receipt)
        view["计入"] = int(receipt.get("id") or 0) in counted_ids
        view["有效偏差单号"] = receipt_target(receipt)
        receipt_views.append(view)

    for view in receipt_views:
        if not view["计入"] and view.get("状态") == "有效":
            view["计入说明"] = "同一区域只计入一份有效回执"
        elif view.get("状态") == "并入":
            view["计入说明"] = "重复登记合并后并入，不重复计入"

    covered = [
        region for region in region_state
        if region["办妥"]
    ]
    signed = [region for region in region_state if region["已签收"]]
    collected = bool(regions) and len(covered) == len(regions)
    signed_all = bool(regions) and len(signed) == len(regions)

    item_views = [_item_view(item) for item in items]
    return {
        "有效偏差单号": effective,
        "偏差": _copy(deviation) if deviation else None,
        "整改区域": regions,
        "整改项": item_views,
        "历史整改项": [
            _item_view(item) for item in items
            if item.get("status") == MERGED_STATUS
        ],
        "回执": receipt_views,
        "分区": region_state,
        "已收齐区域": covered,
        "已签收区域": [region["区域"] for region in signed],
        "待办区域": [region["区域"] for region in region_state if not region["办妥"]],
        "本轮收齐": collected,
        "本轮签收齐": signed_all,
        "合并记录": logs_for_target(effective),
    }


def sync_checklist(target: str) -> None:
    """把分区结果写回偏差记录的整改清单，偏差页读到的就是这份汇总。"""
    data = checklist(target)
    deviation = target_of(find_deviation(target))
    if deviation is None:
        return
    deviation["整改清单"] = [
        {
            "区域": region["区域"],
            "整改项id": region["整改项id"],
            "回执编号": region["回执编号"],
            "巡检人": region["巡检人"],
            "整改意见": region["整改意见"],
            "签收状态": region["签收状态"],
            "办妥": region["办妥"],
        }
        for region in data["分区"]
    ]
    deviation["本轮收齐"] = data["本轮收齐"]
    deviation["已签收区域"] = data["已签收区域"]
    deviation["待办区域"] = data["待办区域"]
    deviation["回执数量"] = len(data["回执"])
    # 处于合并链上的重复记录也要能凭旧号查看原登记与回执，清单指向有效偏差。
    query = str(target or "").strip()
    original = find_deviation(query)
    if original is not None and original is not deviation:
        original["整改清单"] = data["分区"]
        original["本轮收齐"] = False
        original["合并到"] = number_of_deviation(deviation)


def lookup(number: Any) -> dict[str, Any] | None:
    """按任意历史单号查偏差：有效单号、登记来源、合并记录和已有回执。"""
    text = str(number or "").strip()
    original = find_deviation(text)
    if original is None:
        return None
    effective = target_of(original)
    effective_number = number_of_deviation(effective)
    data = checklist(effective_number)
    # 原本挂在旧单号下的意见，合并前也能凭旧号找回。
    aliases = {text}
    if original.get("原偏差单号"):
        aliases.add(str(original["原偏差单号"]))
    own_receipts = [
        _copy(receipt) for receipt in store.rows(RECEIPT)
        if text in {
            str(receipt.get("偏差单号") or ""),
            str(receipt.get("原偏差单号") or ""),
            str(receipt.get("合并到") or ""),
        }
    ]
    logs = logs_for_target(effective_number) if effective_number else []
    return {
        "单号": text,
        "偏差编号": number_of_deviation(original),
        "有效单号": effective_number,
        "已合并": bool(original.get("合并到")),
        "合并到": original.get("合并到"),
        "登记来源": original.get("登记来源") or "偏差登记",
        "偏差": _copy(original),
        "有效偏差": _copy(effective) if effective else None,
        "合并记录": logs,
        "已有回执": own_receipts,
        "回执": data["回执"],
        "整改项": data["整改项"],
        "分区": data["分区"],
        "本轮收齐": data["本轮收齐"],
    }


def _matches(view: dict[str, Any], keyword: str) -> bool:
    needle = keyword.casefold()
    for key in ("偏差单号", "有效偏差单号", "偏差编号", "偏差描述", "整改区域", "整改要求", "巡检人", "领取人"):
        if needle in str(view.get(key) or "").casefold():
            return True
    return False


def board(
    *,
    region: str | None = None,
    status: str | None = None,
    item_id: int | None = None,
    keyword: str | None = None,
    pending_only: bool = False,
) -> dict[str, Any]:
    """整改责任看板：按整改项列出待办，附上所属偏差与最新回执。"""
    items: list[dict[str, Any]] = []
    for item in store.rows(ITEM):
        if item.get("status") in RETIRED_STATUSES:
            continue
        if region and str(item.get("整改区域") or item.get("区域") or "") != region:
            continue
        if status and str(item.get("status") or "") != status:
            continue
        if item_id is not None and int(item.get("id") or 0) != item_id:
            continue
        if pending_only and item.get("status") not in ("待整改", "整改中", "待签收"):
            continue
        view = _item_view(item)
        deviation = target_of(find_deviation(item.get("偏差单号")))
        view["偏差编号"] = number_of_deviation(deviation)
        view["偏差描述"] = (deviation or {}).get("偏差描述") or ""
        view["偏差状态"] = (deviation or {}).get("status") or ""
        view["原偏差单号"] = item.get("原偏差单号")
        view["合并状态"] = item.get("合并状态")
        if keyword and not _matches(view, keyword):
            continue
        items.append(view)

    groups: dict[str, dict[str, Any]] = {}
    for view in items:
        key = str(view.get("有效偏差单号") or view.get("偏差单号") or "")
        group = groups.setdefault(key, {
            "偏差编号": key,
            "偏差描述": view.get("偏差描述"),
            "整改项": [],
            "待办": 0,
        })
        group["整改项"].append(view)
        if view.get("status") in ("待整改", "整改中", "待签收"):
            group["待办"] += 1

    return {
        "items": items,
        "groups": list(groups.values()),
        "total": len(items),
        "待办总数": sum(1 for view in items if view.get("status") in ("待整改", "整改中", "待签收")),
    }


def deviation_board() -> dict[str, Any]:
    """偏差页核对视图：每条偏差列出两区/多区的整改项与是否收齐。

    已标注原单号但尚未正式合并的重复登记，不在有效偏差行里重复出现。
    """
    rows = []
    for deviation in store.rows(DEVIATION):
        number = number_of_deviation(deviation)
        if deviation.get("status") == MERGED_STATUS:
            continue
        effective = target_of(deviation)
        if effective is not None and effective is not deviation:
            continue
        data = checklist(number)
        rows.append({
            "id": deviation.get("id"),
            "偏差编号": number,
            "偏差描述": deviation.get("偏差描述"),
            "状态": deviation.get("status"),
            "整改区域": data["整改区域"],
            "分区": data["分区"],
            "整改项": data["整改项"],
            "回执": data["回执"],
            "合并记录": data["合并记录"],
            "本轮收齐": data["本轮收齐"],
            "本轮签收齐": data["本轮签收齐"],
            "待办区域": data["待办区域"],
        })
    return {"items": rows, "total": len(rows)}
