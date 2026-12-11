# 参考实现契约（防止每次重犯第二次交付的 bug）

技能红线是文字纪律；本文件给「**强制实现契约 + 可复制模板**」，让每次运行不再重犯 EXC当FAIL / 丢note / 自核放水。模板在 [templates/](../templates/)。

## 1. runner 契约（templates/runner_template.py）

- 状态机：`PASS / FAIL / OBS / BLOCKED / SCRIPT_FAIL`。**异常 → SCRIPT_FAIL，绝不 FAIL**。
- handler 显式返回 verdict；**只有 handler 明确判定产品不符才记 FAIL**。runner 兜底捕获异常记 SCRIPT_FAIL + note。
- 每条记录必含 `note`（EXC原因 / BLOCKED原因）、`actual`、`evidence`、`round`、`executedAt`。
- 支持 `--only` / `--redo`；JSONL 即时追加；round 递增取最大。
- 限流闸门；写操作先台账。
- 待复核（PENDING）由 triage 阶段对「FAIL 且无缺陷」者赋予，runner 不直接产 PENDING。

## 2. make_final 契约（系统特定，无通用模板，但契约硬性）

- xlsx：实际原文 = `actual`、证据串 = `evidence`、备注 = `note`（**三者都写，EXC 的 note 不许丢**）。
- 缺陷清单来自 T 的 `triage.json` 的 `confirmed_defects`，**禁止手写硬编码 DEFECTS**。
- 所有计数从数据源计算，**禁止硬编码总数 / 缺陷数 / 通过率**。
- AC 矩阵从 results 填（覆盖用例 → 状态）；一条 AC 覆盖多用例时取最严状态。
- 截图内嵌；声明张数 = 实际嵌入数。

## 3. selfcheck 契约（templates/selfcheck_template.py）

- 数据驱动，**无硬编码计数**。
- 硬门禁（任一 FAIL 即不许交付）：
  - **EXC≠FAIL**：results.jsonl 中 note 含 EXC 的记录 verdict 必须 SCRIPT_FAIL
  - **每条 FAIL 证据非空**（或逐项披露）
  - **不通过用例截图缺项 == 0**（或披露清单）
  - 缺陷双向引用闭合；缺陷来自 triage（非硬编码）
  - 算术闭合（状态加总 = 总数，计数从数据算）
  - 交付目录有且只有四件
- 逐项打印 PASS/FAIL，任何 FAIL 退出非 0。

## 4. 模板用法

1. 复制 `templates/runner_template.py` → `impl/runner.py`，填 `HANDLERS` 与造数 lib、`PLAN` 路径。
2. 复制 `templates/selfcheck_template.py` → `impl/selfcheck.py`，改顶部路径常量与列索引。
3. make_final 按 §2 契约实现（系统特定）。
4. R1 代码审核子代理用本契约逐条核对 W 的代码；R2 报告评审子代理用 §3 硬门禁 + 03 §5.3 复核终稿。
