# web-fullstack-testing-skill

通用 **Web 全栈测试技能**（AI Agent Skill）——让任意 AI Agent 具备对「前端 + 后端 + 数据库」Web 系统做端到端测试的完整方法论，并支持「**两审全自主**」编排：人只审用例与终稿，其间由子代理自主写码/审核/复查/评审。

> 源自一次真实生产系统全栈测试实战（13 个功能模块 + 非功能 + 端到端，243 条用例，三轮迭代，67 个缺陷），全部流程、契约与踩坑教训均已沉淀进本技能；后续两次交付对比暴露的「EXC当FAIL / 丢note / 自核放水 / 缺陷硬编码 / 待复核甩用户」已升级为强制实现契约 + 参考模板。第二次自主交付（V1.4）再暴露「截图跨用例复用/404/空白、PASS 带病 note、半自动冒充 PASS、漏 SQL注入/XSS、AC 无依据翻案」，已新增**硬门禁 J–N** + runner 截图纪律(`capture_shot`)/PASS 降级闸门(`guard_verdict`)，并用真实 V1.4 数据验证全部命中。第三次复核后再做**通用化与防放水加固**：selfcheck 的 sheet 名/缺陷列/用例与缺陷 ID 正则改为**表头+数据自动探测**（换系统通常零改动）；门禁J 以 `results/shots.json` 台账为准、make_final 按用例选图**禁止全局 sha 去重折叠**；门禁K/L 引入 `results/pass_whitelist.json` **逐条登记依据方可豁免**（无登记一律 FAIL）；门禁M 要求探针**已执行且带断言结果**（仅 expected 关键词不算覆盖）。技能模板不含任何业务 URL/库表/计数，业务写死只在项目 impl。终版收尾再把 `05-orchestration.md` 终稿评审关清单补齐 J–N、`02-execution.md` PASS 纪律补白名单豁免与**否定式防误报**（`缺失=无`、`grade 仍为 A` 等肯定断言不误判为带病），模板 K 内置良性断言剔除（歧义项仍走白名单逐条依据），技能与项目实现契约完全一致，并对真实项目复验自核全 PASS。

## 核心理念

**门禁防假 + 启发式保真，二者缺一不可：** 硬门禁 J–N 保证「不造假」（不假 PASS/不虚假清零/截图真实/翻案有据）；[07-discovery-heuristics.md](web-fullstack-testing/references/07-discovery-heuristics.md) 保证「能发现」——与业务无关的 16 类挖掘启发式 + 探索协议，换任何 Web 系统仍能挖出真缺陷，并用 **seed 缺陷演练**（陌生最小系统注入已知缺陷、独立跑、算召回率）证明通用发现力。报告以「真发现 + 证据 + 影响 + 建议」为核心，通过率只是附属。

**一条用例必须三层同时验证，三层全部符合才能记 PASS：**

| 层 | 手段 | 证明什么 |
|---|---|---|
| UI | 无头浏览器真实点击/填表/读弹窗 | 用户看得到正确结果 |
| API | 登录拿 token 直发 HTTP | 服务端行为正确 |
| DB | 只读 SQL 核对 | 数据落库正确 |

**纪律红线（18 条，详见 [04-checklist.md](web-fullstack-testing/references/04-checklist.md)）：** 每个结论可回溯（JSONL 记录 + 截图 + SQL）· 脚本失败≠产品缺陷（异常记 SCRIPT_FAIL，绝不记 FAIL）· 测试数据必清理且台账闭合 · 缺陷双写且来自 triage（禁硬编码）· 限流环境加闸门 · 证据串写清时区 · 一次性问透默认兜底 · **两审全自主 + 子代理编排** · **终稿前强制评审关** · **截图不复用/非404/非空白(J)** · **PASS 不带病(K)** · **半自动不计 PASS(L)** · **强制安全/NFR 覆盖(M)** · **AC 翻案须有据(N)**。

**交付硬门禁（selfcheck_template.py，sheet/列/ID 自动探测，任一 FAIL 不许交付）：** EXC≠FAIL / 每条 FAIL 证据非空 / 不通过截图缺项==0 / 缺陷来自 triage 非硬编码 / 无硬编码计数 / 目录四件，**外加 J 截图不复用非404非空白(以 shots.json 台账为准) · K PASS 不带病(白名单须登记依据) · L 半自动不计 PASS · M 安全/NFR 强制覆盖(须带断言) · N AC 翻案有据**（与上版 AC 矩阵 diff）。

## 两审全自主编排

全程只有**两个人工检查点**：

- **检查点 A【用例评审】**：冷启动环境假设 + 用例清单一次性合并交付，用户增删改/优先级确认。
- **检查点 B【终稿验收】**：四件套终版 + 严格自核全 PASS + 独立评审签字后交付，用户批准/打回。

A→B 之间由 lead 编排子代理自主完成：**W 写码 → R1 代码审核（不 PASS 不许跑）→ X 执行 → T 缺陷复查定性（产 triage.json）→ 生成四件套 → R2 报告评审（不 PASS 修源头重生成重审）**。详见 [references/05-orchestration.md](web-fullstack-testing/references/05-orchestration.md)。

## 七阶段流程

```
阶段-1 冷启动（仅给需求文档时）→ 阶段0 工具检测 → 阶段1 环境与用例准备
→ 阶段2 执行框架搭建 → 阶段3 三层执行（可多轮）→ 阶段4 清理与台账 → 阶段5 报告与自核
```

| 阶段 | 关键内容 | 详细文档 |
|---|---|---|
| -1 | 只给需求文档（SRS/PRD）冷启动：信息索取清单、陌生系统探索（前端 bundle 逆向/API 枚举/DB 结构）、功能点→AC→用例追溯、覆盖矩阵、出口准则 | [references/00-from-srs.md](web-fullstack-testing/references/00-from-srs.md) |
| 0 | 一键检测脚本模板（后端/浏览器/Python库/只读DB/测试账号），缺件处置表 | [references/01-environment.md](web-fullstack-testing/references/01-environment.md) |
| 1-2 | 用例编号与优先级规则、三层判定表（六态含 SCRIPT_FAIL）、lib 公共库契约、JSONL 即时落盘契约（含 note）、断点续跑 | [references/02-execution.md](web-fullstack-testing/references/02-execution.md) |
| 3 | Playwright 实操要点、轮次策略、探针脚本规范、T 缺陷复查定性 | [references/02-execution.md](web-fullstack-testing/references/02-execution.md) |
| 4-5 | 对象台账制、三重删除校验、算术闭合、终版四件套、交叉自核 + 硬门禁、R2 评审关、翻车点表 | [references/03-report.md](web-fullstack-testing/references/03-report.md) |
| 编排 | 两审检查点、子代理分工(W/R1/X/T/R2)、调用契约、终稿前强制评审关、待复核最小化 | [references/05-orchestration.md](web-fullstack-testing/references/05-orchestration.md) |
| 实现 | runner/make_final/selfcheck 硬性契约 + 可复制模板，防重犯 EXC当FAIL/丢note/自核放水 | [references/06-reference-impl.md](web-fullstack-testing/references/06-reference-impl.md) |
| 发现力 | **通用缺陷挖掘**：探索协议(三角图/角色矩阵/状态机/数据流/八问) + 16 类与业务无关启发式(探/断言/取证) + 真发现证据标准 + seed 缺陷换系统演练；保证换系统仍能挖出真问题，而非仅报告自洽 | [references/07-discovery-heuristics.md](web-fullstack-testing/references/07-discovery-heuristics.md) |

## 目录结构

```
web-fullstack-testing/
├─ SKILL.md                     # 主文件：七阶段流程 + 16 条纪律红线 + 两审编排 + 硬门禁J-N（Agent 首先加载）
├─ references/
│  ├─ 00-from-srs.md            # 冷启动：需求文档→用例（探索陌生系统/追溯矩阵/检查点A）
│  ├─ 01-environment.md         # 阶段0 工具检测（含 env_check.py 模板）
│  ├─ 02-execution.md           # 阶段1-3 用例设计/执行框架/UI 实操/断点续跑
│  ├─ 03-report.md              # 阶段4-5 清理台账/缺陷登记/报告与自核（含硬门禁）
│  ├─ 04-checklist.md           # 傻瓜式防呆清单：红线18条/阶段检查表/症状速查表/编排检查点
│  ├─ 05-orchestration.md       # 两审全自主编排：两检查点/子代理分工/终稿前评审关
│  ├─ 06-reference-impl.md      # 参考实现契约：runner/make_final/selfcheck
│  └─ 07-discovery-heuristics.md # 通用缺陷发现力：探索协议+16类启发式+真发现证据+seed换系统演练
└─ templates/
   ├─ runner_template.py        # runner 参考实现：异常→SCRIPT_FAIL、note必写、--only/--redo、capture_shot截图纪律、guard_verdict PASS降级
   └─ selfcheck_template.py     # 严格数据驱动自核（sheet/列/ID 自动探测）：硬门禁(EXC≠FAIL/证据非空/截图==0/缺陷来自triage + J截图台账/K带病PASS+白名单/L半自动/M安全覆盖须带断言/N AC翻案)
```

## 安装

### Claude Code

```bash
# 用户级（所有项目可用）
git clone https://github.com/Z-Zr77/web-fullstack-testing-skill.git
mkdir -p ~/.claude/skills
cp -r web-fullstack-testing-skill/web-fullstack-testing ~/.claude/skills/
```

### DeepSeek Harness (DSH)

将 `web-fullstack-testing/` 文件夹放入 agent preset 的技能目录，或按 profile 配置注册；触发词：测试这个系统 / 跑一遍用例 / 出测试报告 / 验证这个功能。

### 任意 Agent（通用）

把 `SKILL.md` 全文作为系统提示的一部分注入，`references/*.md` 按阶段按需加载，`templates/*.py` 复制到工作目录改用。技能为纯 Markdown + frontmatter（`name` + `description`）+ 参考 Python 模板，无任何平台依赖。

## 触发条件

当任务满足以下任一特征时使用本技能：
- 目标系统有前端 + 后端 + 数据库，要求"测试/验证/回归"
- 要求输出测试报告、缺陷清单、用例执行明细
- 要求 UI、接口、数据库多层核对的功能验证
- 要求「给一份需求文档，AI 自主跑到只审用例 + 验收终稿」的全自主测试

## 环境依赖（被测系统侧）

- Python ≥3.10：`requests` `python-docx` `openpyxl` `pymysql`
- Playwright（无头 Chromium）或系统浏览器 + CDP
- 被测系统：至少 管理员/普通用户 两类测试账号 + 只读数据库账号
- 子代理编排（可选）：harness 支持 subagent/workflow 时启用 W/R1/X/T/R2 分工；不支持时 lead 亲自承担但独立评审关不减

## License

MIT
