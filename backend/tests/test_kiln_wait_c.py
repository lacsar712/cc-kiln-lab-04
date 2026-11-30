"""红测丙：争用失败——未待检/待检双贯验并发，本支收尾亮红。

双席争窑：同一入窑批两路并发提交，
- 待检态只能一路夺标，另一路当场拒绝，全库仅一条已检行；
- 未待检态两路皆拒，不得各留已检行，拒回快照各留一条。
"""
from __future__ import annotations

import threading

import pytest

from app.db import 连接
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服


def _造批(编号: str) -> None:
    确保种子()
    坯批服.新建(
        {"编号": f"BP-{编号}", "釉系": "黑釉", "泥料": "粗陶泥", "件数": 7}
    )
    工艺服.新建(
        {
            "编号": f"CRV-{编号}",
            "名称": "争窑测曲",
            "峰值温度": 1240,
            "保温分钟": 35,
            "升温斜率": 2.1,
            "最低硬度": 7.0,
        }
    )
    入窑服.装载(
        {
            "编号": 编号,
            "坯批编号": f"BP-{编号}",
            "工艺编号": f"CRV-{编号}",
            "窑位": f"窑位-{编号}",
            "实测峰值": 1243,
        }
    )


def _双路提交(入窑编号: str) -> list[dict]:
    栅 = threading.Barrier(2)
    结局: list[dict] = []
    锁 = threading.Lock()

    def 一路(检号: str) -> None:
        栅.wait()
        try:
            贯验服.提交(
                {"编号": 检号, "入窑编号": 入窑编号, "硬度": 7.3, "色差": 0.9}
            )
            果 = {"ok": True, "err": ""}
        except ValueError as exc:
            果 = {"ok": False, "err": str(exc)}
        with 锁:
            结局.append(果)

    t1 = threading.Thread(target=一路, args=("CK-WAIT-C1",))
    t2 = threading.Thread(target=一路, args=("CK-WAIT-C2",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    return 结局


def test_待检批双贯验仅一路夺标():
    编号 = "IN-WAIT-C1"
    _造批(编号)
    入窑服.标待检(编号)
    结局 = _双路提交(编号)
    成功 = [r for r in 结局 if r["ok"]]
    失败 = [r for r in 结局 if not r["ok"]]
    assert len(成功) == 1
    assert len(失败) == 1
    assert "待检" in 失败[0]["err"] or "已出" in 失败[0]["err"] or "已贯验" in 失败[0]["err"]
    conn = 连接()
    try:
        行数 = conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (编号,)
        ).fetchone()[0]
        assert 行数 == 1
        assert conn.execute(
            "SELECT 状态 FROM 入窑批 WHERE 编号=?", (编号,)
        ).fetchone()[0] == "已出"
    finally:
        conn.close()


def test_未待检双贯验皆拒且无已检行():
    编号 = "IN-WAIT-C2"
    _造批(编号)
    结局 = _双路提交(编号)
    assert all(not r["ok"] for r in 结局)
    assert all("待检" in r["err"] for r in 结局)
    conn = 连接()
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (编号,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT 状态 FROM 入窑批 WHERE 编号=?", (编号,)
        ).fetchone()[0] == "在窑"
        拒数 = conn.execute(
            "SELECT COUNT(*) FROM 窑火快照 WHERE 入窑编号=? AND 类型='拒贯验'",
            (编号,),
        ).fetchone()[0]
        assert 拒数 == 2
    finally:
        conn.close()
