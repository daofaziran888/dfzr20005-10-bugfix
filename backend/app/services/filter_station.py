"""过滤工段领域服务：承接采收批次，执行过滤处理，上游采收批次必须已确认。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class FilterStationService(BaseModuleService):
    MODULE = "filter_station"
    ENTITY = "过滤记录"
    OPERATION_TERM = "记录过滤"
    LIST_FIELDS = ["滤网目数", "过滤温度", "过滤时长", "杂质含量", "关联采收批次", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["滤网目数", "过滤温度", "过滤时长", "关联采收批次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录过滤": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        extract_id = values.get("关联采收批次")
        if extract_id is not None:
            try:
                eid = int(extract_id)
            except (ValueError, TypeError):
                return False, f"关联采收批次 ID 无效：{extract_id}"
            if not store.exists("honey_extract", eid):
                return False, f"关联采收批次 {eid} 不存在或已被撤回"
        return True, ""

    def validate_action(self, entry: dict[str, Any], action: str) -> tuple[bool, str]:
        if action == "记录过滤":
            extract_id = entry.get("关联采收批次")
            if extract_id is not None:
                try:
                    eid = int(extract_id)
                except (ValueError, TypeError):
                    return False, f"关联采收批次 ID 无效：{extract_id}"
                if not store.exists_confirmed("honey_extract", eid):
                    return False, f"关联采收批次 {eid} 未确认，请先确认采收批次后再过滤"
        return True, ""

    def list_sources(self) -> dict[str, Any]:
        """过滤可领来源：未撤回的采收批次及其确认状态、已关联的过滤单。

        过滤工段据此核对实际可办的采收批次；已确认且未被领取的标记为可领，
        未确认的属于等料，已填参数的过滤记录保留等待。
        """
        linked: dict[str, list[int]] = {}
        for row in store.rows(self.MODULE):
            if row.get("status") == "已撤回":
                continue
            key = str(row.get("关联采收批次") or "").strip()
            if key:
                linked.setdefault(key, []).append(int(row["id"]))

        items = []
        for row in store.rows("honey_extract"):
            if row.get("status") == "已撤回":
                continue
            linked_ids = linked.get(str(row["id"]), [])
            items.append({
                "id": row["id"],
                "采收日期": row.get("采收日期"),
                "蜜脾数量": row.get("蜜脾数量"),
                "含水率": row.get("含水率"),
                "波美度": row.get("波美度"),
                "负责人": row.get("负责人"),
                "status": row.get("status"),
                "linked_filters": linked_ids,
                "claimable": row.get("status") == "已确认" and not linked_ids,
            })
        return {"entity": "采收批次", "link_field": "关联采收批次", "items": items}