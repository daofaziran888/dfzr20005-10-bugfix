"""采收登记超时后的重试/接班/幂等/确认权限验收测试。

场景还原：采收员张三登记 A 桶时请求超时，直接切去过滤工段；
网络恢复后，接班人李四拿交接凭据接 A，张三也从原页重试同一意图。
分两种情形验收：原请求没到后端、已写入未回包。
A 桶按实际采收批次办过滤（等料保留参数，回执到了继续提交）；
B 桶有独立的已确认来源，照常办理，互不影响。
"""

import threading
import uuid

from app.services import service_for
from app.store import store

A_VALUES = {
    "采收日期": "2026-11-28", "蜜脾数量": "12", "含水率": "19.5%", "波美度": "41.8°Bé",
    "关联蜂群": "1", "关联蜂场": "1",
}
B_VALUES = {
    "采收日期": "2026-11-28", "蜜脾数量": "9", "含水率": "18.2%", "波美度": "42.9°Bé",
    "关联蜂群": "3", "关联蜂场": "2",
}
FILTER_A = {"滤网目数": "180目", "过滤温度": "36°C", "过滤时长": "40min", "杂质含量": "0.04%"}
FILTER_B = {"滤网目数": "220目", "过滤温度": "34°C", "过滤时长": "50min", "杂质含量": "0.02%"}


def _intent() -> tuple[str, str]:
    """前端为一次登记意图生成的 (意图编号, 交接凭据)。"""
    return uuid.uuid4().hex, uuid.uuid4().hex


class TestRetryAndHandover:
    """重试与接班同时发生时的确认权限"""

    def test_written_but_response_lost(self):
        """情形一：原请求已写入未回包 —— 接班取得确认权限，重试只拿回执"""
        svc = service_for("honey_extract")
        before = len(store.rows("honey_extract"))
        intent_id, token = _intent()

        # 张三提交 A：后端已落库，但回包丢失（调用方视为超时）
        entry, missing, receipt = svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")
        assert entry is not None and not missing
        assert receipt["result"] == "created"
        assert receipt["confirm_owner"] == "张三"
        assert receipt["handover_token"] == token  # 负责人能查到自己的交接凭据
        a_id = entry["id"]

        # 李四凭交接凭据接班
        entry2, _, receipt2 = svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token,
            operator="李四", claim=True)
        assert receipt2["result"] == "handover"
        assert receipt2["confirm_owner"] == "李四"
        assert entry2["id"] == a_id  # 同一笔，没有多生成

        # 张三从原页重试同一意图：只拿回执，不夺回确认权限
        entry3, _, receipt3 = svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")
        assert receipt3["result"] == "replayed"
        assert entry3["id"] == a_id
        assert receipt3["confirm_owner"] == "李四"
        assert "handover_token" not in receipt3  # 非负责人看不到凭据

        # 两处行数：同一意图只落一笔
        assert len(store.rows("honey_extract")) == before + 1

        # 同时只有一位值班员能确认：张三被拒，李四可办
        denied, msg = svc.run_action(a_id, "提交确认", operator="张三")
        assert denied is None and "李四" in msg
        confirmed, msg = svc.run_action(a_id, "提交确认", operator="李四")
        assert confirmed is not None and confirmed["status"] == "待确认"
        confirmed, msg = svc.run_action(a_id, "登记采收", operator="李四")
        assert confirmed["status"] == "已确认"

        # 另一位仍可查回执，知道原登记已生效
        receipt_z = svc.get_receipt(intent_id, operator="张三")
        assert receipt_z["status"] == "已确认"
        assert receipt_z["confirm_owner"] == "李四"

    def test_request_never_reached_backend(self):
        """情形二：原请求没到后端 —— 接班直接落库，迟到的重试不多生成"""
        svc = service_for("honey_extract")
        before = len(store.rows("honey_extract"))
        intent_id, token = _intent()

        # 张三的请求丢在路上：后端从未见过该意图（不调用 submit）
        assert svc.get_receipt(intent_id, operator="张三") is None  # 回切查询：尚未生效

        # 李四拿交接凭据接这笔：对后端是新意图，直接落库，负责人是李四
        entry, _, receipt = svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token,
            operator="李四", claim=True)
        assert receipt["result"] == "created"
        assert receipt["confirm_owner"] == "李四"

        # 网络恢复，张三迟到的重试命中同一意图：只给回执
        entry2, _, receipt2 = svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")
        assert receipt2["result"] == "replayed"
        assert entry2["id"] == entry["id"]
        assert len(store.rows("honey_extract")) == before + 1
        assert receipt2["confirm_owner"] == "李四"

    def test_concurrent_retry_and_handover(self):
        """重试与接班真正同时发出：只落一笔，确认权限唯一且归接班人"""
        svc = service_for("honey_extract")
        before = len(store.rows("honey_extract"))
        intent_id, token = _intent()
        svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")

        barrier = threading.Barrier(2)
        results: dict[str, tuple] = {}

        def retry():
            barrier.wait()
            results["retry"] = svc.submit_entry(
                dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")

        def handover():
            barrier.wait()
            results["handover"] = svc.submit_entry(
                dict(A_VALUES), intent_id=intent_id, handover_token=token,
                operator="李四", claim=True)

        threads = [threading.Thread(target=retry), threading.Thread(target=handover)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert len(store.rows("honey_extract")) == before + 1
        assert results["handover"][2]["result"] == "handover"
        assert results["retry"][2]["result"] == "replayed"
        assert results["retry"][0]["id"] == results["handover"][0]["id"]
        receipt = svc.get_receipt(intent_id, operator="李四")
        assert receipt["confirm_owner"] == "李四"

    def test_wrong_handover_token_rejected(self):
        """凭据不符：接班被拒，确认权限不动"""
        svc = service_for("honey_extract")
        intent_id, token = _intent()
        svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")

        entry, missing, receipt = svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token="伪造凭据",
            operator="李四", claim=True)
        assert entry is None
        assert "凭据" in missing[0]
        assert receipt["result"] == "rejected"
        assert svc.get_receipt(intent_id, operator="张三")["confirm_owner"] == "张三"


class TestFilterStationFlow:
    """过滤工段：等料保留参数、真实回执后继续提交、B 桶独立办理"""

    def test_filter_waits_then_proceeds_and_b_unaffected(self):
        extract_svc = service_for("honey_extract")
        filter_svc = service_for("filter_station")
        extracts_before = len(store.rows("honey_extract"))
        filters_before = len(store.rows("filter_station"))

        # A 桶：登记已写入未回包，李四凭交接凭据接班
        intent_a, token_a = _intent()
        extract_svc.submit_entry(
            dict(A_VALUES), intent_id=intent_a, handover_token=token_a, operator="张三")
        a_entry, _, a_receipt = extract_svc.submit_entry(
            dict(A_VALUES), intent_id=intent_a, handover_token=token_a,
            operator="李四", claim=True)
        a_id = a_entry["id"]
        assert a_receipt["confirm_owner"] == "李四"

        # A 尚未确认：过滤等料，值班员已填参数保留在待办里
        filter_a, missing = filter_svc.create_entry({**FILTER_A, "关联采收批次": a_id})
        assert filter_a is not None and not missing
        blocked, msg = filter_svc.run_action(filter_a["id"], "记录过滤", operator="品控员")
        assert blocked is None and "未确认" in msg
        kept = store.find("filter_station", filter_a["id"])
        assert kept["滤网目数"] == FILTER_A["滤网目数"]
        assert kept["过滤温度"] == FILTER_A["过滤温度"]
        assert kept["过滤时长"] == FILTER_A["过滤时长"]

        # B 桶：独立来源，正常登记并确认，不等 A
        intent_b, token_b = _intent()
        b_entry, _, _ = extract_svc.submit_entry(
            dict(B_VALUES), intent_id=intent_b, handover_token=token_b, operator="张三")
        extract_svc.run_action(b_entry["id"], "提交确认", operator="张三")
        extract_svc.run_action(b_entry["id"], "登记采收", operator="张三")
        filter_b, _ = filter_svc.create_entry({**FILTER_B, "关联采收批次": b_entry["id"]})
        done_b, msg = filter_svc.run_action(filter_b["id"], "记录过滤", operator="品控员")
        assert done_b is not None and done_b["status"] == "已确认"
        assert done_b["滤网目数"] == FILTER_B["滤网目数"]

        # 李四确认 A（真实采收回执到达），同一过滤待办继续提交
        extract_svc.run_action(a_id, "提交确认", operator="李四")
        extract_svc.run_action(a_id, "登记采收", operator="李四")
        done_a, msg = filter_svc.run_action(filter_a["id"], "记录过滤", operator="品控员")
        assert done_a is not None and done_a["status"] == "已确认"
        assert int(done_a["关联采收批次"]) == a_id  # 按实际采收批次办过滤

        # 两处行数：采收 +2（A 一笔、B 一笔），过滤 +2（A 等料一笔、B 一笔）
        assert len(store.rows("honey_extract")) == extracts_before + 2
        assert len(store.rows("filter_station")) == filters_before + 2

    def test_filter_sources_reflect_confirmation(self):
        """可领来源：未确认是等料，确认后可领，领取后不再可领"""
        extract_svc = service_for("honey_extract")
        filter_svc = service_for("filter_station")
        intent_id, token = _intent()
        entry, _, _ = extract_svc.submit_entry(
            dict(A_VALUES), intent_id=intent_id, handover_token=token, operator="张三")

        sources = filter_svc.list_sources()
        assert sources["link_field"] == "关联采收批次"
        item = next(i for i in sources["items"] if i["id"] == entry["id"])
        assert item["status"] == "草稿" and item["claimable"] is False

        extract_svc.run_action(entry["id"], "提交确认", operator="张三")
        extract_svc.run_action(entry["id"], "登记采收", operator="张三")
        sources = filter_svc.list_sources()
        item = next(i for i in sources["items"] if i["id"] == entry["id"])
        assert item["status"] == "已确认" and item["claimable"] is True

        filter_entry, _ = filter_svc.create_entry({**FILTER_A, "关联采收批次": entry["id"]})
        sources = filter_svc.list_sources()
        item = next(i for i in sources["items"] if i["id"] == entry["id"])
        assert item["claimable"] is False
        assert filter_entry["id"] in item["linked_filters"]

    def test_misplaced_harvest_fields_not_written_into_filter(self):
        """采收字段错位：不会写进过滤数据"""
        filter_svc = service_for("filter_station")
        before = len(store.rows("filter_station"))

        # 把采收登记原样发到过滤模块：缺过滤必填字段，整笔拒绝
        entry, missing = filter_svc.create_entry(dict(A_VALUES))
        assert entry is None
        assert "滤网目数" in missing
        assert len(store.rows("filter_station")) == before

        # 夹带采收字段也只按过滤字段落库，错位字段被丢弃
        entry2, missing2 = filter_svc.create_entry({
            **FILTER_A, "关联采收批次": 1,
            "采收日期": "2026-11-28", "蜜脾数量": "99",
        })
        assert entry2 is not None and not missing2
        assert "采收日期" not in entry2
        assert "蜜脾数量" not in entry2
