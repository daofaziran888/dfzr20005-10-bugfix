"""模块服务基类：共享查询、登记、动作和统计骨架，业务差异留在各模块文件。"""
from __future__ import annotations

import secrets
from typing import Any

from app.store import store


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        """子类可覆写此方法，在创建前进行跨模块数据验证。
        Returns (ok, error_message)."""
        return True, ""

    def validate_action(self, entry: dict[str, Any], action: str) -> tuple[bool, str]:
        """子类可覆写此方法，在执行动作前进行跨模块数据验证。
        Returns (ok, error_message)."""
        return True, ""

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing

        ok, msg = self.validate_create(values)
        if not ok:
            return None, [msg]

        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def submit_entry(
        self,
        values: dict[str, Any],
        *,
        intent_id: str | None = None,
        handover_token: str | None = None,
        operator: str | None = None,
        claim: bool = False,
    ) -> tuple[dict[str, Any] | None, list[str], dict[str, Any] | None]:
        """带登记意图的入口：同一意图幂等，接班凭据移交确认权限。

        返回 (entry, missing, receipt)：
        - 无 intent_id：按普通登记处理，receipt 为 None；
        - 意图已存在且凭据匹配：不重写落库，只返回回执（replayed）；
          claim=True 且操作人不同则确认权限移交（handover）；
        - 意图不存在：落库并登记意图（created）。
        """
        if not intent_id:
            entry, missing = self.create_entry(values)
            return entry, missing, None

        # 查台账、落库、登记意图必须原子完成，否则重试与接班并发时会重复建单
        with store.intent_lock():
            record = store.find_intent(self.MODULE, intent_id)
            if record is not None:
                entry = store.find(self.MODULE, record["entry_id"])
                if handover_token != record["handover_token"]:
                    return None, ["交接凭据不符，登记意图未被受理"], self._receipt(
                        record, entry, viewer=operator, result="rejected")
                if claim and operator and operator != record["confirm_owner"]:
                    record["confirm_owner"] = operator
                    if entry is not None:
                        entry["confirm_owner"] = operator
                    return entry, [], self._receipt(
                        record, entry, viewer=operator, result="handover")
                return entry, [], self._receipt(
                    record, entry, viewer=operator, result="replayed")

            entry, missing = self.create_entry(values)
            if entry is None:
                return None, missing, None
            token = handover_token or secrets.token_hex(8)
            record = store.register_intent(
                self.MODULE,
                intent_id=intent_id,
                entry_id=int(entry["id"]),
                operator=operator,
                token=token,
            )
            entry["intent_id"] = intent_id
            entry["confirm_owner"] = operator
            return entry, [], self._receipt(record, entry, viewer=operator, result="created")

    def _receipt(
        self,
        record: dict[str, Any],
        entry: dict[str, Any] | None,
        *,
        viewer: str | None = None,
        result: str = "receipt",
    ) -> dict[str, Any]:
        """办理回执：任何值班员都能查，但交接凭据只出示给当前确认负责人。"""
        receipt = {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "intent_id": record["intent_id"],
            "entry_id": record["entry_id"],
            "operator": record.get("operator"),
            "confirm_owner": record.get("confirm_owner"),
            "status": entry.get("status") if entry is not None else "已归档",
            "result": result,
        }
        if viewer is not None and viewer == record.get("confirm_owner"):
            receipt["handover_token"] = record["handover_token"]
        return receipt

    def get_receipt(self, intent_id: str, *, operator: str | None = None) -> dict[str, Any] | None:
        """按登记意图查回执，供超时后核对原登记是否生效。"""
        record = store.find_intent(self.MODULE, intent_id)
        if record is None:
            return None
        entry = store.find(self.MODULE, record["entry_id"])
        return self._receipt(record, entry, viewer=operator)

    def list_sources(self) -> dict[str, Any] | None:
        """可领来源清单；默认模块没有上游来源，返回 None。"""
        return None

    def run_action(
        self, entry_id: int, action: str, operator: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        owner = entry.get("confirm_owner")
        if owner and operator and str(operator) != str(owner):
            return None, f"该{self.ENTITY}的后续确认由{owner}负责，{operator}无权办理"

        ok, msg = self.validate_action(entry, action)
        if not ok:
            return None, msg

        entry["status"] = target
        entry["pending"] = target != self.STATUS_ORDER[-1]
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        return entry, f"{self.ENTITY}已{action}"

    def domain_snapshot(self) -> dict[str, Any]:
        """返回本模块的状态统计与业务对象，供其他模块读取。"""
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }