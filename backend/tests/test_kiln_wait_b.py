"""红测乙：旁路把半验误标全待检对齐绿，本支再亮红。

形态甲下旁路批永不产出窑检行：
- 旁路后强贯验必须拒绝，半验影单列归档（窑火快照·半验影）；
- 快照不得与出窑检并轨，合格率/水位/硬度合计不得把半验影充绿；
- 对拍三面联查外，半验影挂独立键，禁混读。
"""
from __future__ import annotations

import pytest

from app.db import 连接
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 报表 as 报表服
from app.services import 旁路 as 旁路服
from app.services import 统计 as 统计服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服


def _造旁路批(编号: str = "IN-WAIT-B") -> str:
    确保种子()
    坯批服.新建(
        {"编号": f"BP-{编号}", "釉系": "钧红", "泥料": "紫金土", "件数": 5}
    )
    工艺服.新建(
        {
            "编号": f"CRV-{编号}",
            "名称": "半验测曲",
            "峰值温度": 1280,
            "保温分钟": 30,
            "升温斜率": 3.0,
            "最低硬度": 6.8,
        }
    )
    入窑服.装载(
        {
            "编号": 编号,
            "坯批编号": f"BP-{编号}",
            "工艺编号": f"CRV-{编号}",
            "窑位": f"窑位-{编号}",
            "实测峰值": 1281,
        }
    )
    入窑服.标待检(编号)
    旁路服.入匣(
        {"编号": f"BX-{编号}", "入窑编号": 编号, "原因": "裂纹半验"}
    )
    return 编号


def test_旁路强贯验拒绝且无已检行():
    编号 = _造旁路批()
    with pytest.raises(ValueError, match="旁路"):
        贯验服.提交(
            {"编号": "CK-WAIT-B", "入窑编号": 编号, "硬度": 7.8, "色差": 0.6}
        )
    conn = 连接()
    try:
        assert conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (编号,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT 状态 FROM 入窑批 WHERE 编号=?", (编号,)
        ).fetchone()[0] == "旁路"
    finally:
        conn.close()


def test_半验影单列归档且中文可读():
    编号 = _造旁路批()
    with pytest.raises(ValueError):
        贯验服.提交(
            {"编号": "CK-WAIT-B2", "入窑编号": 编号, "硬度": 7.8, "色差": 0.6}
        )
    conn = 连接()
    try:
        影 = conn.execute(
            "SELECT * FROM 窑火快照 WHERE 入窑编号=? AND 类型='半验影'",
            (编号,),
        ).fetchall()
        assert len(影) == 1
        assert "旁路" in 影[0]["详情"]
        # 半验影不得混进出窑检正账
        assert conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (编号,)
        ).fetchone()[0] == 0
        痕 = conn.execute(
            "SELECT * FROM 操作痕 WHERE 动作='半验影' AND 对象=?",
            (编号,),
        ).fetchall()
        assert len(痕) == 1
    finally:
        conn.close()


def test_半验影不充绿_合格率与水位不并轨():
    编号 = _造旁路批()
    with pytest.raises(ValueError):
        贯验服.提交(
            {"编号": "CK-WAIT-B3", "入窑编号": 编号, "硬度": 7.8, "色差": 0.6}
        )
    率 = 报表服.出窑合格率()
    assert 率["出窑检"] == 0
    assert 率["旁路"] == 1
    assert 率["合格率"] == 0.0
    w = 统计服.水位()
    assert w["旁路待处置"] >= 1
    assert w["已出窑检"] == 0
    # 快照计数独立成键，不借水位既有键充数
    assert "半验影数" in w
    assert w["半验影数"] == 1


def test_对拍半验影挂独立键账实仍旁路():
    编号 = _造旁路批()
    with pytest.raises(ValueError):
        贯验服.提交(
            {"编号": "CK-WAIT-B4", "入窑编号": 编号, "硬度": 7.8, "色差": 0.6}
        )
    snap = 贯验服.对拍(编号)
    assert snap["账实"] == "旁路"
    assert snap["出窑检"] is None
    assert snap["旁路匣"] is not None
    assert "半验影" in snap
    assert len(snap["半验影"]) == 1
    assert "旁路" in snap["半验影"][0]["详情"]
