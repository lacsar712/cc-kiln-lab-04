"""双席争窑并发脚本：核对「贯验须先待检」在并发下的拒回痕迹。

两组场景：
1. 待检批双路贯验：仅一路夺标，另一路中文拒绝，全库仅一条已检行；
2. 未待检批双路贯验：两路皆拒（含「待检」中文），无已检行，快照各留一条拒贯验。

用法：python scripts/争窑并发.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

_tmp = tempfile.mkdtemp(prefix="kiln-争窑-")
os.environ["数据目录"] = str(Path(_tmp) / "data")
os.environ["夹具目录"] = str(ROOT / "fixtures")

from app.db import 连接, 初始化库  # noqa: E402
from app.seed import 确保种子  # noqa: E402
from app.services import 入窑 as 入窑服  # noqa: E402
from app.services import 坯批 as 坯批服  # noqa: E402
from app.services import 工艺 as 工艺服  # noqa: E402
from app.services import 贯验 as 贯验服  # noqa: E402


def _造批(编号: str) -> None:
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


def _双路(入窑编号: str) -> list[dict]:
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

    ts = [
        threading.Thread(target=一路, args=(f"CK-{入窑编号}-1",)),
        threading.Thread(target=一路, args=(f"CK-{入窑编号}-2",)),
    ]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return 结局


def _痕迹() -> list[dict]:
    conn = 连接()
    try:
        痕 = conn.execute(
            "SELECT 动作,对象,详情,发生于 FROM 操作痕 "
            "WHERE 动作 IN ('拒贯验','半验影') ORDER BY 编号"
        ).fetchall()
        照 = conn.execute(
            "SELECT 类型,入窑编号,来源编号,详情,发生于 FROM 窑火快照 "
            "WHERE 类型 IN ('拒贯验','半验影') ORDER BY 编号"
        ).fetchall()
        return [dict(r) for r in 痕], [dict(r) for r in 照]
    finally:
        conn.close()


def main() -> int:
    确保种子()
    初始化库()
    失败: list[str] = []

    # 场景一：待检批争窑
    号1 = "IN-RACE-待检"
    _造批(号1)
    入窑服.标待检(号1)
    局1 = _双路(号1)
    成 = [r for r in 局1 if r["ok"]]
    败 = [r for r in 局1 if not r["ok"]]
    print(f"[场景一·待检争窑] 成功 {len(成)} 路，拒绝 {len(败)} 路；拒因：{[r['err'] for r in 败]}")
    if len(成) != 1 or len(败) != 1:
        失败.append("场景一：应恰好一路夺标一路被拒")

    # 场景二：未待检批争窑
    号2 = "IN-RACE-在窑"
    _造批(号2)
    局2 = _双路(号2)
    print(f"[场景二·未待检争窑] 成功 {sum(r['ok'] for r in 局2)} 路，拒绝 {sum(not r['ok'] for r in 局2)} 路；拒因：{[r['err'] for r in 局2]}")
    if any(r["ok"] for r in 局2) or not all("待检" in r["err"] for r in 局2 if not r["ok"]):
        失败.append("场景二：未待检双路应皆拒且拒因含待检中文")

    conn = 连接()
    try:
        检1 = conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (号1,)
        ).fetchone()[0]
        检2 = conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", (号2,)
        ).fetchone()[0]
        态2 = conn.execute(
            "SELECT 状态 FROM 入窑批 WHERE 编号=?", (号2,)
        ).fetchone()[0]
    finally:
        conn.close()
    print(f"[正账核对] 待检批已检行={检1}（应=1），未待检批已检行={检2}（应=0），未待检批状态={态2}（应=在窑）")
    if 检1 != 1 or 检2 != 0 or 态2 != "在窑":
        失败.append("正账行数/状态不符")

    痕, 照 = _痕迹()
    print("\n== 操作痕拒回（中文可读） ==")
    for r in 痕:
        print(f"  {r['发生于']}｜{r['动作']}｜{r['对象']}｜{r['详情']}")
    print("== 窑火快照归档（中文可读） ==")
    for r in 照:
        print(f"  {r['发生于']}｜{r['类型']}｜{r['入窑编号']}｜来源 {r['来源编号']}｜{r['详情']}")
    if not 痕 or not 照:
        失败.append("拒回痕迹缺失，不可读")

    print("\n结论：" + ("全部通过 ✅" if not 失败 else "存在失败 ❌ " + "；".join(失败)))
    return 1 if 失败 else 0


if __name__ == "__main__":
    raise SystemExit(main())
