# web-fullstack-testing-skill

通用 **Web 全栈测试技能**（AI Agent Skill）——让任意 AI Agent 具备对「前端 + 后端 + 数据库」Web 系统做端到端测试的完整方法论。

> 源自一次真实生产系统全栈测试实战（13 个功能模块 + 非功能 + 端到端，243 条用例，三轮迭代，67 个缺陷），全部流程、契约与踩坑教训均已沉淀进本技能。

## 核心理念

**一条用例必须三层同时验证，三层全部符合才能记 PASS：**

| 层 | 手段 | 证明什么 |
|---|---|---|
| UI | 无头浏览器真实点击/填表/读弹窗 | 用户看得到正确结果 |
| API | 登录拿 token 直发 HTTP | 服务端行为正确 |
| DB | 只读 SQL 核对 | 数据落库正确 |

**纪律红线：** 每个结论可回溯（JSONL 记录 + 截图 + SQL）· 脚本失败≠产品缺陷 · 测试数据必清理且台账闭合 · 缺陷双写登记 · 限流环境加闸门 · 证据串写清时区。

## 七阶段流程

```
阶段-1 冷启动（仅给需求文档时）→ 阶段0 工具检测 → 阶段1 环境与用例准备
→ 阶段2 执行框架搭建 → 阶段3 三层执行（可多轮）→ 阶段4 清理与台账 → 阶段5 报告与自核
```

| 阶段 | 关键内容 | 详细文档 |
|---|---|---|
| -1 | 只给需求文档（SRS/PRD）冷启动：信息索取清单、陌生系统探索（前端 bundle 逆向/API 枚举/DB 结构）、功能点→AC→用例追溯、覆盖矩阵、出口准则 | [references/00-from-srs.md](web-fullstack-testing/references/00-from-srs.md) |
| 0 | 一键检测脚本模板（后端/浏览器/Python库/只读DB/测试账号），缺件处置表 | [references/01-environment.md](web-fullstack-testing/references/01-environment.md) |
| 1-2 | 用例编号与优先级规则、三层判定表、lib 公共库契约（造数/清理/限流闸门/重试）、JSONL 即时落盘契约 | [references/02-execution.md](web-fullstack-testing/references/02-execution.md) |
| 3 | Playwright 实操要点、轮次策略、探针脚本规范 | [references/02-execution.md](web-fullstack-testing/references/02-execution.md) |
| 4-5 | 对象台账制、三重删除校验、算术闭合、报告三件套、**12 条交叉自核清单**、9 条翻车点表 | [references/03-report.md](web-fullstack-testing/references/03-report.md) |

## 目录结构

```
web-fullstack-testing/
├─ SKILL.md                     # 主文件：七阶段流程 + 纪律红线（Agent 首先加载）
└─ references/
   ├─ 00-from-srs.md            # 冷启动：需求文档→用例（探索陌生系统/追溯矩阵）
   ├─ 01-environment.md         # 阶段0 工具检测（含 env_check.py 模板）
   ├─ 02-execution.md           # 阶段1-3 用例设计/执行框架/UI 实操
   ├─ 03-report.md              # 阶段4-5 清理台账/缺陷登记/报告与自核
   └─ 04-checklist.md           # 傻瓜式防呆清单：红线10条/阶段检查表/症状速查表/宁停勿猜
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

把 `SKILL.md` 全文作为系统提示的一部分注入，`references/*.md` 按阶段按需加载。技能为纯 Markdown + frontmatter（`name` + `description`），无任何平台依赖。

## 触发条件

当任务满足以下任一特征时使用本技能：
- 目标系统有前端 + 后端 + 数据库，要求"测试/验证/回归"
- 要求输出测试报告、缺陷清单、用例执行明细
- 要求 UI、接口、数据库多层核对的功能验证

## 环境依赖（被测系统侧）

- Python ≥3.10：`requests` `python-docx` `openpyxl` `pymysql`
- Playwright（无头 Chromium）或系统浏览器 + CDP
- 被测系统：至少 管理员/普通用户 两类测试账号 + 只读数据库账号

## License

MIT
