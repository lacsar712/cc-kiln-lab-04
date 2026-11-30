"""出窑硬度/色差贯验与窑账对拍。

形态甲（窑火快照表 + 拒回刷）：
- 贯验写口只认「待检」态，未待检/旁路/已出当场拒绝并写中文拒回；
- 事务内条件更新夺标，双席争窑仅一路成功；
- 半验影与拒回单列归档于窑火快照，永不混进出窑检正账与硬度合计。
"""
from __future__ import annotations

from datetime import datetime

from app.db import 连接, 初始化库
from app.services import 入窑 as 入窑服
from app.services import 工艺 as 工艺服
from app.services import 旁路 as 旁路服
from app.services import 窑规 as 窑规服


def 列表() -> list[dict]:
    初始化库()
    conn = 连接()
    try:
        rows = conn.execute("SELECT * FROM 出窑检 ORDER BY 检于 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 详情(编号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 出窑检 WHERE 编号=?", (编号,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def 禁验原因(入窑编号: str) -> str | None:
    """读出未待检禁验中文；可贯验返回 None。"""
    批 = 入窑服.详情(入窑编号)
    if not 批:
        return "入窑批不存在"
    态 = 批["状态"]
    if 态 == "旁路" or 旁路服.是否已旁路(入窑编号):
        return "该入窑批已入旁路匣，禁止出窑贯验：半验不得充绿"
    if 态 == "在窑":
        return "入窑批尚未标待检，禁止贯验：先待检再贯验"
    if 态 == "已出":
        return "入窑批已出窑，禁止重复贯验"
    return None


def _归档(类型: str, 入窑编号: str, 来源编号: str, 详情: str) -> None:
    """拒回/半验影单列归档：窑火快照 + 操作痕各一中文行，不并正账。"""
    初始化库()
    现 = datetime.now().isoformat(timespec="seconds")
    conn = 连接()
    try:
        conn.execute(
            "INSERT INTO 窑火快照(类型,入窑编号,来源编号,详情,发生于) "
            "VALUES (?,?,?,?,?)",
            (类型, 入窑编号, 来源编号, 详情, 现),
        )
        conn.execute(
            "INSERT INTO 操作痕(动作,对象,详情,发生于) VALUES (?,?,?,?)",
            (类型, 入窑编号, 详情, 现),
        )
        conn.commit()
    finally:
        conn.close()


def 提交(payload: dict) -> dict:
    编号 = str(payload.get("编号") or "").strip()
    入窑编号 = str(payload.get("入窑编号") or "").strip()
    硬度 = float(payload.get("硬度") or 0)
    色差 = float(payload.get("色差") or 0)
    备注 = str(payload.get("备注") or "")
    if not 编号 or not 入窑编号:
        raise ValueError("编号与入窑编号必填")
    批 = 入窑服.详情(入窑编号)
    if not 批:
        raise ValueError("入窑批不存在")
    # 闸口：贯验须先待检，否则当场拒绝并留中文拒回
    因 = 禁验原因(入窑编号)
    if 因:
        类型 = "半验影" if 批["状态"] == "旁路" else "拒贯验"
        _归档(类型, 入窑编号, 编号, 因)
        raise ValueError(因)
    工 = 工艺服.详情(批["工艺编号"])
    if not 工:
        raise ValueError("工艺缺失")
    硬度门槛 = max(float(工["最低硬度"]), 窑规服.浮值("最低硬度", 6.5))
    色差上限 = 窑规服.浮值("最高色差", 2.5)
    if 硬度 < 硬度门槛:
        raise ValueError(f"硬度 {硬度} 低于门槛 {硬度门槛}，应入旁路而非强绿")
    if 色差 > 色差上限:
        raise ValueError(f"色差 {色差} 超过上限 {色差上限}，应入旁路")
    结论 = "合格"
    现 = datetime.now().isoformat(timespec="seconds")
    conn = 连接()
    try:
        if conn.execute("SELECT 1 FROM 出窑检 WHERE 编号=?", (编号,)).fetchone():
            raise ValueError("贯验编号已存在")
        # 条件夺标：仅待检态可置已出，双路争窑只有一路 rowcount=1
        cur = conn.execute(
            "UPDATE 入窑批 SET 状态=? WHERE 编号=? AND 状态='待检'",
            ("已出", 入窑编号),
        )
        if cur.rowcount != 1:
            conn.rollback()
            竞态因 = "贯验争用失败：入窑批已非待检态（已出或已旁路），禁止重复贯验"
            _归档("拒贯验", 入窑编号, 编号, 竞态因)
            raise ValueError(竞态因)
        conn.execute(
            "INSERT INTO 出窑检(编号,入窑编号,硬度,色差,结论,检于,备注) VALUES (?,?,?,?,?,?,?)",
            (编号, 入窑编号, 硬度, 色差, 结论, 现, 备注),
        )
        conn.execute(
            "UPDATE 坯批 SET 状态=? WHERE 编号=?", ("已出", 批["坯批编号"])
        )
        conn.execute(
            "INSERT INTO 操作痕(动作,对象,详情,发生于) VALUES (?,?,?,?)",
            ("出窑贯验", 编号, f"硬度{硬度}/色差{色差}", 现),
        )
        conn.commit()
        return 详情(编号) or {}
    finally:
        conn.close()


def 快照列(类型: str | None = None) -> list[dict]:
    """窑火快照独立归档口：拒贯验/半验影/待检凭证，不与出窑检混读。"""
    初始化库()
    conn = 连接()
    try:
        if 类型:
            rows = conn.execute(
                "SELECT * FROM 窑火快照 WHERE 类型=? ORDER BY 编号 DESC", (类型,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM 窑火快照 ORDER BY 编号 DESC"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 对拍(入窑编号: str) -> dict:
    """入窑批与出窑检/旁路匣三面联查，半验影挂独立键，禁混读。"""
    批 = 入窑服.详情(入窑编号)
    if not 批:
        raise ValueError("入窑批不存在")
    conn = 连接()
    try:
        检 = conn.execute(
            "SELECT * FROM 出窑检 WHERE 入窑编号=?", (入窑编号,)
        ).fetchone()
        匣 = conn.execute(
            "SELECT * FROM 旁路匣 WHERE 入窑编号=?", (入窑编号,)
        ).fetchone()
        影 = conn.execute(
            "SELECT * FROM 窑火快照 WHERE 入窑编号=? AND 类型='半验影' "
            "ORDER BY 编号 DESC",
            (入窑编号,),
        ).fetchall()
        return {
            "入窑": 批,
            "出窑检": dict(检) if 检 else None,
            "旁路匣": dict(匣) if 匣 else None,
            # 独立键单列，不并入出窑检
            "半验影": [dict(r) for r in 影],
            "禁验原因": 禁验原因(入窑编号),
            "账实": (
                "旁路"
                if 匣
                else ("已出合格" if 检 else "在窑未结")
            ),
        }
    finally:
        conn.close()
