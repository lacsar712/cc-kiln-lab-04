# 窑火台 · cc-kiln-lab

**领域**：其他垂类行业 · **其他**  
**题号前缀**：`kiln-*`  
**端口**：9000  
**登录**：admin / 123456

## 主链（与衡尺盘 / 桥索台正交）

坯批名册 → 温曲线工艺锁定 → 入窑装载 → 标待检 → 裂窑旁路匣 → 出窑硬度贯验 → 窑规

离线样本与夹具驱动，**不接真窑 PLC / 真传感器总线**。禁止做成量化回测或跨链锁定换皮。

### 骨签 kiln-04-贯验须先待检

- 贯验写口只认入窑批「待检」态；在窑/旁路/已出当场拒绝并写中文拒回，不做前端灰按钮。
- 形态甲：`窑火快照` 表单列归档 `待检凭证`/`拒贯验`/`半验影`，永不混进 `出窑检` 正账、硬度合计与合格率。
- 双席争窑：事务内条件更新夺标（`UPDATE … WHERE 状态='待检'`），并发仅一路成功。
- 读引用分叉：贯验下拉只读 `/api/入窑/待检`；对拍半验影挂独立键。
- 复现脚本：`python scripts/争窑并发.py`；红测 `tests/test_kiln_wait_{a,b,c}.py`。

## 技术栈

- 后端：Flask + Waitress + SQLite
- 前端：多 HTML 真翻页 + 顶栏胶囊（炭灰底朱砂强调）
- 测试：pytest

## 自检

```powershell
python scripts/_baseline_thickness.py cc-kiln-lab
python scripts/_smoke_lab_access.py --dir claude-workspace/cc-kiln-lab
```
