"""统一资源接口：查询、导出、登记和动作按模块 key 分派到领域服务。"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult
from app.services import service_for

router = APIRouter(prefix="/api", tags=["业务资源"])


def require_service(module: str):
    service = service_for(module)
    if service is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    return service


@router.get("/{module}", response_model=PageResult[dict])
def list_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, total = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/{module}/export")
def export_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, _ = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=1, size=1_000_000)
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *service.LIST_FIELDS, "status"])
    for item in items:
        values = [item.get("id"), *(item.get(field, "") for field in service.LIST_FIELDS),
                  item.get("status", "")]
        writer.writerow([
            "'" + str(value) if str(value or "").startswith(("=", "+", "-", "@")) else value
            for value in values
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{module}.csv"'},
    )


@router.get("/{module}/sources", response_model=dict)
def list_sources(module: str) -> dict[str, Any]:
    """可领来源清单：如下游工段可领取的上游单据，由各领域服务自行定义。"""
    service = require_service(module)
    sources = service.list_sources()
    if sources is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY}没有可领来源")
    return sources


@router.get("/{module}/receipts/{intent_id}", response_model=dict)
def get_receipt(
    module: str,
    intent_id: str,
    operator: str | None = Query(default=None),
) -> dict[str, Any]:
    """登记意图回执：超时或切页后据此核对原登记是否生效、确认负责人是谁。"""
    service = require_service(module)
    receipt = service.get_receipt(intent_id, operator=operator)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"未找到登记意图 {intent_id} 的回执")
    return receipt


@router.get("/{module}/{entry_id}", response_model=dict)
def get_entry(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return entry


@router.post("/{module}", response_model=ActionResult)
def create_entry(module: str, payload: EntryPayload) -> ActionResult:
    service = require_service(module)
    entry, missing, receipt = service.submit_entry(
        payload.values,
        intent_id=payload.intent_id,
        handover_token=payload.handover_token,
        operator=payload.operator,
        claim=payload.claim,
    )
    if missing:
        if receipt is not None:
            # 意图已存在但凭据不符等情况，missing 里是完整说明
            return ActionResult(ok=False, message="；".join(missing), receipt=receipt)
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    message = f"{service.ENTITY}已登记"
    if receipt is not None:
        message = {
            "created": f"{service.ENTITY}已登记",
            "replayed": f"该登记意图已受理，{service.ENTITY}不重复登记",
            "handover": f"已凭交接凭据接班，{service.ENTITY}确认权限移交{receipt['confirm_owner']}",
        }.get(receipt["result"], message)
    return ActionResult(ok=True, message=message, entry=entry, receipt=receipt)


@router.post("/{module}/{entry_id}/actions", response_model=ActionResult)
def run_action(module: str, entry_id: int, payload: ActionPayload) -> ActionResult:
    service = require_service(module)
    entry, message = service.run_action(entry_id, payload.action.strip(), operator=payload.operator)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
