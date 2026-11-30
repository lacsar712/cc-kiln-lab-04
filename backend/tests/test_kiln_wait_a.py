"""红测甲：未待检入窑仍贯验成功，本支先亮红。

主能力「贯验须先待检」：
- 在窑态直接贯验必须当场拒绝，且留下中文拒回与快照归档；
- 标待检后闸口才放行；
- 夹具键「未待检直接贯验」须可复现拦截。
"""
from __future__ import annotations

import pytest

from app.db import 连接, 初始化库
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 夹具 as 夹具服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服


def _造在窑批(编号: str = "IN-WAIT-A") -> str:
    确保种子()
    坯批服.新建(
        {"编号": f"BP-{编号}", "釉系": "青瓷", "泥料": "高岭泥", "件数": 6}
    )
    工艺服.新建(
        {
            "编号": f"CRV-{编号}",
            "名称": "待检测曲",
            "峰值温度": 1240,
            "保温分钟": 40,
            "升温斜率": 2.0,
            "最低硬度": 7.0,
        }
    )
    批 = 入窑服.装载(
        {
            "编号": 编号,
            "坯批编号": f"BP-{编号}",
            "工艺编号": f"CRV-{编号}",
            "窑位": f"窑位-{编号}",
            "实测峰值": 1242,
        }
    )
    assert 批["状态"] == "在窑"
    return 编号


def test_未待检贯验当场拒绝且不留已检行():
    编号 = _造在窑批()
    with pytest.raises(ValueError, match="待检"):
        贯验服.提交(
            {"编号": "CK-WAIT-A", "入窑编号": 编号, "硬度": 7.5, "色差": 1.0}
        )
    conn = 连接()
    try:
        # 硬度账不得出现已检行，入窑批仍停在在窑
        assert conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (编号,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT 状态 FROM 入窑批 WHERE 编号=?", (编号,)
        ).fetchone()[0] == "在窑"
    finally:
        conn.close()


def test_禁验原因可读中文():
    编号 = _造在窑批()
    因 = 贯验服.禁验原因(编号)
    assert 因 is not None
    assert "待检" in 因


def test_拒回快照与操作痕中文可查():
    编号 = _造在窑批()
    with pytest.raises(ValueError):
        贯验服.提交(
            {"编号": "CK-WAIT-A2", "入窑编号": 编号, "硬度": 7.5, "色差": 1.0}
        )
    conn = 连接()
    try:
        快照 = conn.execute(
            "SELECT * FROM 窑火快照 WHERE 入窑编号=? AND 类型='拒贯验'",
            (编号,),
        ).fetchall()
        assert len(快照) == 1
        assert "待检" in 快照[0]["详情"]
        痕 = conn.execute(
            "SELECT * FROM 操作痕 WHERE 动作='拒贯验' AND 对象=?",
            (编号,),
        ).fetchall()
        assert len(痕) == 1
        assert "待检" in 痕[0]["详情"]
    finally:
        conn.close()


def test_标待检写凭证后闸口放行():
    编号 = _造在窑批()
    待检 = 入窑服.标待检(编号)
    assert 待检["状态"] == "待检"
    conn = 连接()
    try:
        凭证 = conn.execute(
            "SELECT * FROM 窑火快照 WHERE 入窑编号=? AND 类型='待检凭证'",
            (编号,),
        ).fetchall()
        assert len(凭证) == 1
        assert "待检" in 凭证[0]["详情"]
    finally:
        conn.close()
    # 待检集读引用分叉：只含待检、不含在窑
    待检集 = {r["编号"] for r in 入窑服.待检列()}
    assert 编号 in 待检集
    检 = 贯验服.提交(
        {"编号": "CK-WAIT-A3", "入窑编号": 编号, "硬度": 7.4, "色差": 0.8}
    )
    assert 检["结论"] == "合格"
    assert 贯验服.禁验原因(编号) is not None  # 已出后同样不可再验


def test_夹具未待检直接贯验被拦():
    确保种子()
    果 = 夹具服.装未待检贯验()
    assert 果["结果"] == "已拦住"
    assert "待检" in 果["错误"]
    conn = 连接()
    try:
        assert conn.execute("SELECT COUNT(*) FROM 出窑检").fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM 窑火快照 WHERE 类型='拒贯验'"
        ).fetchone()[0] >= 1
    finally:
        conn.close()
