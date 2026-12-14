---
name: web-fullstack-testing
description: Web 系统三层全栈测试：UI（浏览器实操）+ 接口（HTTP）+ 数据库（只读 SQL）三层同时验证一条用例，覆盖工具环境检测、用例设计、执行框架、缺陷登记、证据截图、数据清理台账、报告生成与自核复查的完整流程；支持「两审全自主」编排——人只审用例与终稿，其间由子代理自主写码/审核/复查/评审。当用户要求"测试这个系统/网站/前后端"、"跑一遍用例"、"出测试报告"、"验证这个功能"且目标是有前端+后端+数据库的 Web 系统时使用。
---

# Web 系统三层全栈测试

对「前端 + 后端 + 数据库」的 Web 系统做端到端测试。**核心原则：一条用例必须三层同时验证，三层全部符合才能记 PASS**——UI 层证明用户看得到正确结果，接口层证明服务端行为正确，数据层证明落库正确。任何一层不符即记不通过或待复核，禁止凭单层现象下结论。

## 总流程（七阶段 + 两审编排）

```
阶段-1 冷启动（仅给需求文档时）→ 阶段0 工具检测 → 阶段1 环境与用例准备
→ 阶段2 执行框架搭建 → 阶段3 三层执行（可多轮）→ 阶段4 清理与台账 → 阶段5 报告与自核
```

**两审全自主编排**（lead 必读 [references/05-orchestration.md](references/05-orchestration.md)）：全程只有**两个人工检查点**——**A 用例评审**（阶段1末）、**B 终稿验收**（阶段5末）。A→B 之间由 lead 编排子代理自主完成写码(W)/代码审核(R1)/执行(X)/缺陷复查定性(T)/报告评审(R2)，不再向用户要决策（硬阻塞除外）。**终稿前必过强制评审关**（05 §4），缺一不许交付。

**冷启动**：用户只给需求文档（SRS/PRD）时，先走 [references/00-from-srs.md](references/00-from-srs.md)——一次问全系统地址/测试账号/只读DB账号（拿不到按降级/自行探索，并把假设并入用例评审点一并确认），探索陌生系统画出「页面×API×表」三角图（前端 bundle 逆向 + API 探测 + DB 结构枚举），从功能点/AC 设计用例并建覆盖矩阵，出口准则全部满足才开跑。

**防呆**：全程对照 [references/04-checklist.md](references/04-checklist.md)——开工/收工按阶段勾检查表，任何异常先查症状速查表，对不上号宁停勿猜。

### 阶段 0：测试工具环境检测（先于一切）

写任何用例前，先运行环境探测脚本确认工具链可用，缺什么装什么。检测清单与脚本模板见 [references/01-environment.md](references/01-environment.md)：

1. **后端可达性**：`GET <base>/api/health` 或任意公开接口，记录 base URL
2. **浏览器**：无头 Chromium/Firefox 可启动（Playwright 或系统浏览器 + CDP）
3. **Python**：`requests` / `httpx`、`python-docx`、`openpyxl`、数据库驱动（`pymysql`/`psycopg2`）
4. **数据库**：只读账号连通、核心表清单、字符集与时区
5. **测试账号**：至少 管理员/普通用户/只读 三类，确认可登录
6. **输出目录**：结果目录、截图目录、报告目录（分开建）

任何一项不可用：能装的装（记录版本），装不了的（无权限/内网限制）记为该维度阻塞，不得静默跳过。

### 阶段 1：环境与用例准备

- 用例编号 **`TC-<模块>-<两位序号>`**（示例 `TC-SUBJ-010`；模块缩写大写，须匹配 selfcheck 默认正则 `TC-[A-Z]+-\d+`，不得省略 `TC-` 前缀），字段：名称/优先级(P0-P2)/类型(功能/边界/安全/兼容/一致性/性能/端到端)/预期/**验证层级**。设计方法见 [references/02-execution.md](references/02-execution.md)，**通用缺陷挖掘启发式见 [references/07-discovery-heuristics.md](references/07-discovery-heuristics.md)**
- 优先级判定：P0=主流程与安全越权，P1=常用功能与数据完整性，P2=文案/样式/体验
- 每条用例标注验证层级：**有前端页面的功能/边界/一致性/兼容/端到端用例必须 `UI+API+DB` 三层**；`API+DB`/`仅 API` 仅限确无前端页面者（纯接口/性能/安全/定时任务），且须逐条在 `results/design_downgrades.json` 登记具体理由（豁免须依据，类比 pass_whitelist）。**设计期门禁 O（`selfcheck --design-only`）在检查点 A 执行前硬卡：缺层无依据 → FAIL，不许进入执行**（见 [references/02-execution.md](references/02-execution.md) §1.2）。
- **用例评审门＝检查点 A（执行前必过）**：全部用例设计完成后，把**冷启动环境假设 + 用例清单**合并为一份交付物（xlsx/csv，含 功能点来源、AC 追溯、优先级、预期、**验证层级 + 三层覆盖统计**），**先跑 `python impl/selfcheck.py --design-only` 通过（门禁 O）**，再交用户增删改与优先级确认；确认后才进入阶段 2。用户未回复时按清单执行，但**门禁 O 仍为执行前置（不过不许跑）**，且报告须显著标注「三层覆盖率 X%、用例未经用户评审」。这是用户第一次介入，环境信息不单独再问一轮。

### 阶段 2：执行框架搭建

写公共库（详见 [references/02-execution.md](references/02-execution.md) 第三节）；**runner 用参考模板** [templates/runner_template.py](templates/runner_template.py)（契约见 [references/06-reference-impl.md](references/06-reference-impl.md)）：
- `lib`：登录、造数（mkUser/mk<实体>，全部带测试前缀——前缀是项目约定常量，冷启动检查点 A 确认，默认 `t111_`）、清理、限流闸门、重试
- 结果落盘：**每条执行即时追加 JSONL**（不攒内存，崩了不丢），字段：id/round/status/actual/expected/evidence/**note**/executedAt
- 状态机：PASS/FAIL/OBS/BLOCKED/**SCRIPT_FAIL**/待复核/未执行；**异常→SCRIPT_FAIL（绝不FAIL）**；FAIL 且无缺陷 → 待复核（由 triage 赋予），先查脚本再查产品
- **代码审核关 R1**：执行前由 code-reviewer 子代理按红线审 runner/lib（EXC分离/note/证据/选择器/限流/台账），不 PASS 不许跑

### 阶段 3：三层执行

- 每条用例先 API 层拿基准 → UI 层真实点击 → DB 层只读核对，任一层不符记 FAIL 并写明哪层
- **断点续跑（中断后必做）**：每个回合开工先对账（后台任务、api_results.jsonl、ledger.json），已完成=每个 id 取最大 round 最后行，差集带 `--only` 续跑——详见 [references/02-execution.md](references/02-execution.md) §1.7
- **脚本失败 ≠ 产品缺陷**：定位/等待/断言写错导致的失败必须修脚本重跑（记 SCRIPT_FAIL），不允许把脚本失败计入产品不通过
- 界面截图：不通过用例必截，命名 `TC-XXX-NNN-视图.png`；**PASS 用例若截图也须干净**——每用例唯一命名、非 404/错误页、非空白、不得跨用例复用（runner `capture_shot()` 落 `results/shots.json` 台账 + selfcheck 门禁J；make_final 按台账取该用例自己的图内嵌，**禁止全局 sha 去重折叠**，详见 02 §1.5.1）
- **PASS 纪律**：note/actual 含未解决问题词（null/缺失/未校验/越权成功…）或靠人工核对/人工确认/目视的，`guard_verdict()` 自动降级 OBS，不许带病 PASS（门禁K/L，02 §1.5.2）；确已解决/已补自动断言仍要 PASS 须在 `results/pass_whitelist.json` 逐条登记依据豁免
- 专项探针（验证缺陷复现、找根因）单独目录，不混入用例截图
- **缺陷复查定性 T**：执行后由 triage 子代理复现 FAIL、区分脚本/产品、定性分级、把待复核压到最小，产 `triage.json`（缺陷清单的唯一来源，禁止手写硬编码）

### 阶段 4：清理与台账

- **台账制**：每个创建的对象（kind,id,name,来源用例）登记 ledger.json；删除走接口并三重校验（接口 200 → DB 行消失 → UI 不再显示）
- 删除失败（403/级联依赖）的残留逐项记录清理状态，最终报告如实披露，不得宣称"全部清理"
- 测试数据全部带测试前缀（项目约定，默认 `t111_`，冷启动检查点 A 确认）+ 随机后缀，绝不复用/碰真实数据；数据库只读，物理清理须 DBA 确认

### 阶段 5：报告与自核

**终版交付四件**（形态硬性要求与 docx 章节模板见 [references/03-report.md](references/03-report.md) §5.2），交付目录里有且只有这四个文件：
1. `<系统名>_测试报告_V<版本>.docx`（封面/环境快照/总览/结论/缺陷与待复核队列/逐模块明细**截图内嵌**/数据安全/建议/附录）
2. `用例执行明细.xlsx`（缺陷清单 + 全量用例原文 + 统计）
3. `截图说明文档_V<版本>.docx`（每张截图：用例号/页面/说明+缩略图，按模块分组）
4. `AC覆盖矩阵_V<版本>.csv`（每条验收标准 → 覆盖用例 → 状态 → 说明）

- **md 报告只是过程快照，禁止当终版交付**；截图 PNG 源库/JSONL/台账是工作数据，留工作目录，不进交付目录
- 禁止 `xxx_最新1234` 时间戳副本（更新即覆盖同一文件名）；打包前清 `~$` 锁文件
- 待复核条目独立成章、按严重度排序、给人工定性建议；通过率口径写明（已定性/待复核分开报）
- 数据必须**交叉自核**（用 [templates/selfcheck_template.py](templates/selfcheck_template.py) 严格模板，sheet/列/ID 自动探测、换系统通常零改动）：用例三处一致、缺陷双向引用闭合、算术闭合、截图声明张数=实际嵌入数，**外加硬门禁：EXC≠FAIL / 每条FAIL证据非空 / 截图缺项==0 / 缺陷来自triage非硬编码 / 无硬编码计数 / J截图不复用非404非空白 / K PASS不带病(白名单须登记依据) / L半自动不计PASS / M安全NFR强制覆盖(须带断言) / N AC翻案有据 / O设计期三层覆盖(缺层须design_downgrades依据,`--design-only`执行前硬卡)**——全部逐项打印 PASS/FAIL
- 自核不过不改报告——修数据源头，重生成，再核
- **报告评审关 R2 + 终稿前强制评审关**：四件套生成后由 report-reviewer 子代理对抗式复核（实质+§5.3），不 PASS 则修源头重生成重审（V1.0→V1.1→…）；**05 §4 评审关全过 + R2 签字**才到**检查点 B**交用户验收

## 纪律红线（违反即返工）

1. 不允许无证据断言：每个结论可回溯到 JSONL 记录 + 截图 + SQL
2. 不允许把「脚本失败」「环境阻塞」计入产品不通过，也不允许计入通过；**异常必须记 SCRIPT_FAIL，绝不记 FAIL**
3. 不允许跳过清理；残留必须逐项披露
4. 不允许在用户开着 Office 文件时覆盖生成（先查 `~$` 锁文件，提示用户关闭）
5. 缺陷必须双写：缺陷登记表（编号/等级/发现用例/证据/影响/建议）+ 用例记录的 defectId，两边都要有；**缺陷来自 triage.json，禁止手写硬编码**
6. 限流环境加闸门（如 ≤80 请求/分钟），429 重试带退避，性能压测前先探容量
7. 时区：数据库 UTC 存储 + 前端 +8 展示是常态，证据串写清两个时间，换算后要自检算术
8. **先问后装+先扫后装**：往用户机器装任何软件/库/内核前先征得同意，装在隔离目录并登记位置；**装前先全局扫描本机已有可复用资产**（playwright 包与浏览器缓存、DB 客户端、运行时——见 01 §0.2），能复用不重装，确需新装须说明为何不能复用
9. **清理不碰工具**：清理范围只含测试数据；用户授权安装的工具（playwright 等）永不自动删除，卸载须单独征得同意
10. **终版形态不打折**：md 只是过程快照，终版必须按 03 §5.2 出齐**四件**，交付目录有且只有这四件，无时间戳副本与锁文件——任何理由（待复核多/时间紧）都不允许降级为纯 md 交付
11. **一次性问透，默认兜底**：凡需用户拍板的节点，把所有待决问题**凑齐一次问完**，每问附推荐默认值；用户没答或跳过 → **按默认方案执行**并记录"哪些决策走了默认"——不许挤牙膏式反复追问，也不许因缺答案就停摆
12. **两审全自主 + 子代理编排**：全程只有检查点 A（用例评审）与 B（终稿验收）两个人工介入；A→B 之间由 lead 派子代理自主写码/审核/复查/评审（05），不许把执行/定性/评审的活儿甩回给用户
13. **终稿前强制评审关**：出终稿前必过 05 §4 全部关卡（EXC已重分类重跑/证据非空/待复核最小化/缺陷来自triage/R2独立评审签字/严格自核全PASS/目录四件）——缺一不许交付；R1 代码审核不 PASS 不许执行
14. **截图不复用/非404/非空白**：每用例唯一命名，同哈希不得跨用例还判 PASS，截前验非错误页、截后验非空白（门禁J）
15. **PASS 不带病 + 半自动不计 PASS**：note/actual 含未解决问题词、或靠人工核对/人工确认/目视的，一律降 OBS（门禁K/L + runner guard_verdict）；豁免须 `pass_whitelist.json` 逐条登记依据
16. **强制安全/NFR 覆盖 + AC 翻案有据**：路径穿越/越权/SQL注入/XSS/CORS/时区/会话超时/文件绕过/级联嵌套/唯一管理员逐项须有**已执行带断言结果**的探针（仅 expected 关键词不算覆盖；缺项写 coverage_gaps.json 理由，门禁M）；上版不通过→本版通过的 AC 必填重测/修复依据（门禁N）

> 本节为摘要；**执行口径以 [references/04-checklist.md](references/04-checklist.md) 的「全程红线 18 条」完整清单为准**（含清零判定=DB 前缀扫描等逐条细则）。

## 详细规范（按需加载）

| 文件 | 内容 |
|---|---|
| [references/00-from-srs.md](references/00-from-srs.md) | 冷启动：只给需求文档时——信息索取清单、陌生系统探索、SRS→功能点→AC→用例追溯、强制安全/NFR覆盖清单、出口准则 |
| [references/01-environment.md](references/01-environment.md) | 阶段0 工具检测脚本模板、缺件处置、目录结构 |
| [references/02-execution.md](references/02-execution.md) | 用例设计/优先级、三层判定、公共库与 JSONL 契约、UI 执行要点、截图纪律与PASS纪律、断点续跑与崩溃恢复 |
| [references/03-report.md](references/03-report.md) | 终版交付四件形态、docx 章节模板、交付目录纪律、交叉自核清单、缺陷登记规范、常见翻车点 |
| [references/04-checklist.md](references/04-checklist.md) | **傻瓜式防呆清单**：全程红线、按阶段开工/收工检查表、症状速查表、宁停勿猜清单 |
| [references/05-orchestration.md](references/05-orchestration.md) | **两审全自主编排**：两检查点、子代理分工(W/R1/X/T/R2)、调用契约、终稿前强制评审关、待复核最小化 |
| [references/06-reference-impl.md](references/06-reference-impl.md) | **参考实现契约**：runner/make_final/selfcheck 硬性契约，防重犯 EXC当FAIL/丢note/自核放水 |
| [references/07-discovery-heuristics.md](references/07-discovery-heuristics.md) | **通用缺陷发现力**：探索协议(三角图/角色矩阵/状态机/数据流/八问)+16类与业务无关挖掘启发式(探/断言/取证)+真发现证据标准+seed缺陷换系统演练；保证换系统仍能挖出真问题 |
| [templates/runner_template.py](templates/runner_template.py) | runner 参考实现：异常→SCRIPT_FAIL、note必写、--only/--redo 续跑、capture_shot 截图纪律(唯一命名/哈希去重/404/空白检测)、guard_verdict PASS降级闸门 |
| [templates/selfcheck_template.py](templates/selfcheck_template.py) | 严格数据驱动自核（sheet/列/ID 自动探测）：硬门禁(EXC≠FAIL/证据非空/截图==0/缺陷来自triage/目录四件 + J截图复用404空白/K PASS带病+白名单/L半自动/M安全NFR覆盖须带断言/N AC翻案/O设计三层覆盖)；`--design-only` 仅跑设计期门禁O |
| [templates/case_list_template.py](templates/case_list_template.py) | 用例清单 skeleton 生成器：产出含必需列（用例编号 TC-/优先级/类型/验证层级/前置条件/执行步骤/预期/关联功能点/关联AC/降级理由）+ 统计 + AC覆盖矩阵 + 环境假设 sheet，过门禁O 的列契约 |
| [templates/discover_env_template.py](templates/discover_env_template.py) | 解释器+浏览器一致性发现：运行时探明本机齐备解释器与可复用浏览器/版本配对，写 results/env.json 本机台账（不写死路径/不 setx），新会话先读台账复用（见 01 §0.2.1） |
