# 参考实现契约（防止每次重犯第二次交付的 bug）

技能红线是文字纪律；本文件给「**强制实现契约 + 可复制模板**」，让每次运行不再重犯 EXC当FAIL / 丢note / 自核放水。模板在 [templates/](../templates/)。

## 1. runner 契约（templates/runner_template.py）

- 状态机：`PASS / FAIL / OBS / BLOCKED / SCRIPT_FAIL`。**异常 → SCRIPT_FAIL，绝不 FAIL**。
- handler 显式返回 verdict；**只有 handler 明确判定产品不符才记 FAIL**。runner 兜底捕获异常记 SCRIPT_FAIL + note。
- 每条记录必含 `note`（EXC原因 / BLOCKED原因）、`actual`、`evidence`、`round`、`executedAt`。
- 支持 `--only` / `--redo`；JSONL 即时追加；round 递增取最大。
- 限流闸门；写操作先台账。
- 待复核（PENDING）由 triage 阶段对「FAIL 且无缺陷」者赋予，runner 不直接产 PENDING。
- **截图纪律 `capture_shot(page, cid, step)`**：唯一命名 `<cid>-<step>.png`；截前 `_page_is_error()` 验非 404/错误页；截后验非空白（<`MIN_SHOT_BYTES`=2000）；sha256 跨用例查重（`_SHOT_REGISTRY`）+ `KNOWN_BAD_SHOT_HASHES` 黑名单；审计台账 `_SHOT_AUDIT` 由 `flush_shots()` 落 `results/shots.json` 供门禁J 复核。**禁止手拼共享截图文件名**。
- **PASS 降级闸门 `guard_verdict(out, cid)`**：仅对 PASS；note 含 `NOTE_PROBLEM` 或 actual 含 `ACTUAL_PROBLEM`（null/缺失/未校验/越权成功…）→ 降 OBS；含 `MANUAL_WORDS`（人工核对/人工确认/人工验证/目视/肉眼/半自动…）→ 降 OBS；截图 flags 非空（复用/404/空白）→ 降 OBS。run_case 返回前必过此闸门。
- **通用性**：runner 模板不含任何 BASE_URL/库表/业务逻辑；`HANDLERS={}` 留空给项目填；`EXECUTOR`/`PLAN`/路径为顶部约定常量。换系统只填 handlers 与造数 lib。

## 2. make_final 契约（系统特定，无通用模板，但契约硬性）

- xlsx：实际原文 = `actual`、证据串 = `evidence`、备注 = `note`（**三者都写，EXC 的 note 不许丢**）。
- 缺陷清单来自 T 的 `triage.json` 的 `confirmed_defects`，**禁止手写硬编码 DEFECTS**。
- 所有计数从数据源计算，**禁止硬编码总数 / 缺陷数 / 通过率**。
- AC 矩阵从 results 填（覆盖用例 → 状态）；一条 AC 覆盖多用例时取最严状态。**复测版与上版 diff，上版不通过→本版通过的翻案说明列必填重测/修复依据（门禁N）**。
- **截图内嵌按用例选图**：从 `results/shots.json` 台账取**该用例自己的** `<cid>-*.png` 内嵌；**禁止全局 sha256 去重把多用例截图折叠成一张**（V1.4 翻车：28 张复用图被去重后张冠李戴）。声明张数 = 实际嵌入数；每用例图必须真是该用例页面。
- **PASS 白名单语义**：带问题词/人工核对的用例默认降 OBS；若确已解决或已补自动断言而仍要记 PASS，须在 `results/pass_whitelist.json` 逐条登记 `{cid: "已解决/已补自动断言 + 依据"}`，自核 K/L 凭此豁免；**无登记一律 FAIL**。禁止为凑通过率批量加白名单。

## 3. selfcheck 契约（templates/selfcheck_template.py）

- 数据驱动，**无硬编码计数**。
- **自动探测（通用化）**：sheet 名（用例/缺陷）、缺陷列索引、用例与缺陷 ID 正则均按表头+数据自动探测（`pick_sheets`/`_col`/`detect_id_re`），换系统通常零改动；仅顶部目录/文件名约定常量需核对。
- 硬门禁（任一 FAIL 即不许交付）：
  - **EXC≠FAIL**：results.jsonl 中 note 含 EXC 的记录 verdict 必须 SCRIPT_FAIL
  - **每条 FAIL 证据非空**（或逐项披露）
  - **不通过用例截图缺项 == 0**（或披露清单）
  - 缺陷双向引用闭合；缺陷来自 triage（非硬编码）
  - 算术闭合（状态加总 = 总数，计数从数据算）
  - 交付目录有且只有四件
  - **门禁J 截图不复用/非404/非空白**：以 `results/shots.json` 台账为准（每用例唯一命名），台账 flags 非空、同 sha256 跨 ≥2 用例且含 PASS、已知坏图、过小空白=FAIL
  - **门禁K PASS 不带病**：PASS 用例 note/actual 含未解决问题词=FAIL，除非 `pass_whitelist.json` 登记「已解决+依据」
  - **门禁L 半自动不计 PASS**：note/actual 含人工核对/人工确认/目视/半自动等词的 PASS=FAIL，除非白名单登记「已补自动断言+依据」
  - **门禁M 安全/NFR 强制覆盖（须带断言）**：路径穿越/越权/SQL注入/XSS/CORS/时区/会话超时/文件绕过/级联嵌套/唯一管理员 逐项须有**已执行且带断言结果**（关键词+非空actual+PASS/FAIL）的用例覆盖；仅在 expected 文本出现关键词不算覆盖；缺项须在 `coverage_gaps.json` 写不适用理由
  - **门禁N AC 翻案有据**：与 `PREV_AC`（上版 AC 矩阵）diff，上版不通过→本版通过且说明无重测/修复依据=FAIL（列名按表头定位，优先「本版状态/最终状态」，跳过 V1.x 历史列）
  - **门禁O 设计期三层覆盖（执行前置）**：用例清单须含「验证层级」列；有界面功能/边界/一致性/兼容/端到端用例必须 `UI+API+DB`，缺层须 `results/design_downgrades.json` 逐条登记具体理由（确无页面/纯接口/性能）否则 FAIL；安全/性能/NFR 豁免。`selfcheck --design-only [--cases 路径]` 在检查点 A 执行前硬卡，交付期复核同一项。根因：曾出现设计稿仅 2.9% 三层（功能用例批量标 API+DB 钻降级出口）
- 逐项打印 PASS/FAIL，任何 FAIL 退出非 0。

## 4. 模板用法

0. 先跑 `templates/discover_env_template.py --workdir 工作根` 得 `results/env.json`（本机齐备解释器 + 可复用浏览器 + 版本配对，见 [01-environment.md](01-environment.md) §0.2.1）；**后续 env_check / runner / 探针一律用台账 `python_executable` 运行**，浏览器 launch 前以环境变量传 `playwright_browsers_path`（不 setx）。新会话先读台账复用，失效再重跑 discover。
1. 复制 `templates/runner_template.py` → `impl/runner.py`，填 `HANDLERS` 与造数 lib、`PLAN` 路径。
2. 复制 `templates/selfcheck_template.py` → `impl/selfcheck.py`，核对顶部目录/文件名约定常量（sheet/列/ID 已自动探测，通常无需改）。
   - **设计期**：用例清单产出后、检查点 A 执行前，跑 `python impl/selfcheck.py --design-only [--cases 用例清单.xlsx]`，门禁 O 不过不许进入执行；缺层降级须先写 `results/design_downgrades.json`。
3. make_final 按 §2 契约实现（系统特定）。
4. R1 代码审核子代理用本契约逐条核对 W 的代码；R2 报告评审子代理用 §3 硬门禁 + 03 §5.3 复核终稿。
