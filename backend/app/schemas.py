"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None
    receipt: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None
    # 登记意图编号：同一意图重试幂等，不会多生成一笔
    intent_id: str | None = None
    # 交接凭据：接班人凭它接手这笔登记的后续确认
    handover_token: str | None = None
    # 值班员：确认负责人判定的依据
    operator: str | None = None
    # 是否接班办理：True 且凭据匹配时确认权限移交给 operator
    claim: bool = False


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None
    operator: str | None = None
