# 阶段 1-3：用例设计、三层判定与执行框架

## 1.1 用例设计

- 编号 `TC-<模块>-<两位序号>`；**模块表从被测系统的 SRS 功能点 / system_map 生成**（每个功能模块一组用例）+ 非功能 NFR + 端到端 E2E。示例（某教学管理系统 13 模块）：认证与权限/主题/用户/学科/课程/小组/作业提交/代码查看与评论/评分/成绩汇总/通知中心/仪表板/通用交互
- 优先级：**P0** 主流程、安全越权、数据丢失；**P1** 常用功能、边界值、级联一致性；**P2** 文案、样式、体验
- 类型：功能 / 边界 / 安全（越权·注入·XSS）/ 兼容 / 性能 / 端到端
- 每条用例写清**可判定**的预期（含具体数值/状态码/文案），避免"显示正常"这类无法核对的说法
- **强制安全/NFR 覆盖清单**（selfcheck 门禁M 逐项核对，缺项须在 `coverage_gaps.json` 写明不适用理由）：路径穿越、越权（水平/垂直）、SQL注入、XSS、CORS、时区/时间边界、会话超时、文件类型绕过（zip/RAR/双扩展名）、级联删除嵌套、唯一管理员保护。清单详见 [00-from-srs.md](00-from-srs.md) §强制覆盖。V1.4 曾漏 SQL注入/XSS，门禁M 会抓。
- **设计期门禁 O（三层覆盖，执行前置硬门）**：用例清单必须含「验证层级」列。有前端页面的功能/边界/一致性/兼容/端到端用例必须 `UI+API+DB`；缺层须在 `results/design_downgrades.json` 逐条登记具体理由（确无页面/纯接口/性能），否则 FAIL。检查点 A 跑 `python impl/selfcheck.py --design-only [--cases 用例清单.xlsx]`，**不过不许进入执行**。交付期 selfcheck 复核同一项。根因：曾出现设计稿仅 2.9% 三层（大量功能用例标 API+DB/仅API 钻降级出口），门禁 O 把「靠自觉」变「机器硬卡」。

## 1.2 三层判定规则

| 层 | 手段 | 通过标准 |
|---|---|---|
| UI | 无头浏览器真实点击/填表/读弹窗与 toast | 界面结果正确、文案正确、无报错弹窗 |
| API | 登录拿 token 后直发 HTTP | 状态码 + 响应体关键字段符合预期 |
| DB | 只读 SQL 核对 | 行存在/物理删除/字段值/级联行数与预期一致 |

- 三层全符 → PASS；任一层不符 → FAIL（写明哪层、期望 vs 实际）；UI 无法自动化验证的点 → 手工描述 + 截图
- **降级须依据（设计期）**：`API+DB`/`仅 API` 只用于确无前端页面的用例（纯接口/性能/安全/定时任务）；有界面的功能/边界/一致性用例缺层＝违规，须在 `design_downgrades.json` 逐条写明理由才可豁免（门禁 O）。禁止把有界面功能用例批量标 API+DB 来省事。
- **状态机六态**：PASS / FAIL / OBS / BLOCKED / **SCRIPT_FAIL** / 待复核。**脚本/环境异常（EXC：TypeError/Timeout/选择器/断言写错）一律记 SCRIPT_FAIL，绝不记 FAIL**——这是红线2，也是第二次交付翻车的根因（runner 把异常一律记 FAIL）。
- FAIL 且复现稳定 → 录入缺陷；SCRIPT_FAIL → 修脚本重跑（round+1），**不允许把脚本失败当产品不通过**；只有「产品 FAIL 但无法归因的真歧义」才记待复核（由 triage 阶段赋予，见 [05-orchestration.md](05-orchestration.md) §7）

## 1.3 公共库契约（lib 模块）

```javascript
// 登录与角色
login(username, password) -> { token }           // 失败重试1次
userToken(u), adminToken()                        // 各角色 token 缓存
// 造数（全部带测试前缀 + 6位随机后缀，防碰撞防误删；前缀为项目约定，默认 t111_）
mkUser(role), mk<实体>(…)   // 实体函数名按被测系统替换，如 mkSubject/mkLesson
submitHomework(token, lessonId, file), addStudent(token, subjectId, userId)  // 业务动作同理按系统实体对应
// 清理
safeRm(kind, id, delPath)                         // 试专用删除路径→常规删除→级联删父对象；逐级记录
// 限流闸门：全局令牌桶 + 429 退避重试
gate(capPerMin = 80)                              // 压测前先探容量再定 cap
// 重试与超时
retry(fn, times = 3, backoffMs)                   // 网络错误与 5xx 才重试，4xx 不重试
```

Python 侧对应 `requests.Session` + 全局 `RateLimiter`。**所有写操作前先登记台账**：

```json
// ledger.json（示例：kind/name/byCase 取值取自某教学系统，仅作示例；契约以字段名为准）
{"created": [{"kind":"lesson","id":"216","name":"t111_探针课_a1b2c3","byCase":"TC-NFR-009","at":"..."}],
 "deleted": [{"kind":"lesson","id":"216","at":"...","via":"cascade subject#180"}],
 "byCase": {"TC-XXX-000": [{"kind":"lesson","id":"216"}]}}
```

## 1.4 执行记录 JSONL 契约（results/api_results.jsonl）

**runner 用参考模板** [../templates/runner_template.py](../templates/runner_template.py)（契约见 [06-reference-impl.md](06-reference-impl.md)）。**每条执行完立刻追加一行**（进程崩溃不丢数据），字段如下——下方示例记录的**值**取自教学系统，仅作示例；契约以字段名为准：

```json
{"id":"TC-SUBJ-010","round":3,"verdict":"PASS","module":"学科管理","moduleCode":"SUBJ",
 "priority":"P1","type":"功能","expected":"...","actual":"...（含三层各自结果）",
 "evidence":["TC-SUBJ-010-list.png"],"note":"","defectId":null,"executor":"impl/runner.py",
 "executedAt":"2026-12-09T02:14:55.000Z","durationMs":8123,"layer":"ui+api+db","refs":["DEF-010"]}
```

- **`note` 字段必写**：EXC 原因 / BLOCKED 原因 / 待复核依据都进 note；make_final 必须把 note 落进 xlsx 备注列（第二次交付丢 note 导致 EXC 原因不可见）。`verdict` 六态含 SCRIPT_FAIL；异常兜底记 SCRIPT_FAIL + note="EXC: ..."。
- `round` 从 1 递增；重跑产生新行，**取最大 round 的最后一行**为最终状态（历史行保留作审计）
- `defectId` 用缺陷登记表的**旧编号**，报告侧用 OLD2NEW 映射成新编号（编号一旦发布不许变，只能追加）
- 同一用例多轮结果矛盾时：最新轮为准，矛盾本身写进 actual 备注

## 1.5 UI 执行要点（Playwright）

- 选择器优先级：`get_by_role` > `get_by_text(精确)` > CSS；先在页面上探存在再点击，**禁止盲点坐标**
- 弹窗/确认框：原生 confirm 用 dialog 事件；组件弹窗读按钮文本再点；toast 用文本断言
- 等待：`wait_for_selector`/`wait_for_response`，固定 sleep 只允许在动画后（≤1s）
- 上传类用例：`set_input_files` 直接喂文件；大文件（>10MB）单独标性能风险
- 截图：失败即截全页 `page.screenshot(full_page=True)`；关键中间态（确认框弹出时）单独截。**截图纪律见 §1.5.1，PASS 用例的截图尤其要干净**
- 浏览器控制台错误与失败请求一并抓取写进 actual（`page.on('console')` / `page.on('requestfailed')`）

### 1.5.1 截图纪律（对照 V1.4 翻车，红线）

V1.4 交付暴露三类截图造假/失真，runner 参考模板已内置 `capture_shot()` + `guard_verdict()` 兜底，执行时必须遵守：

1. **每用例唯一命名** `<cid>-<step>.png`（如 `TC-SUBJ-010-list.png`）。**禁止多用例共用一张截图**——selfcheck 门禁J 按 sha256 跨用例查重，同哈希出现在 ≥2 个用例且含 PASS 即判 FAIL。
2. **截前验非 404/错误页**：当前页 URL/标题含 404/not found/error/页面不存在 时不得当作有效证据；把已知错误页截图的 sha256 填进 `KNOWN_BAD_SHOT_HASHES`。
3. **截后验非空白**：文件 < `MIN_SHOT_BYTES`(默认2000字节) 视为渲染失败/空白，不得计 PASS。
4. **复用/404/空白 → 自动降级 OBS**：`guard_verdict()` 检测到截图 flags 非空时把 PASS 降为 OBS 并在 note 写明原因，绝不把「带病截图」撑成 PASS。
5. 截图审计台账 `results/shots.json`（`{cid:[{file,sha256,bytes,url,flags}]}`）由 `flush_shots()` 落盘，供 selfcheck 门禁J 独立复核。

### 1.5.2 PASS 纪律（note/actual 不得带病，红线）

- **PASS 的 note/actual 不得含未解决问题词**：`null/缺失/未校验/未取到/不生效/未生效/待复核/仍有/仍为/恒为/恒定/数据丢失/越权成功/注入成功`。命中 → `guard_verdict()` 自动降级 OBS（selfcheck 门禁K 事后复核）。
- **半自动/人工核对不计自动 PASS**：靠人工看截图判定的用例 verdict 给 **OBS**，note 写「人工核对:...」；含 `人工核对/人工复核/半自动/见截图人工/手动核对/人工确认/人工验证/目视/肉眼/看图` 的 PASS 会被降级（selfcheck 门禁L）。
- **白名单豁免（须逐条依据）**：确已解决、或已补自动断言而仍要记 PASS 的，在 `results/pass_whitelist.json` 登记 `{cid: "已解决/已补自动断言 + 依据"}`，门禁K/L 凭此豁免；无登记一律 FAIL。禁止为凑通过率批量加白名单。
- **否定式/肯定断言不是带病（防误报）**：问题词须看语义——`缺失=无`（缺失项为零）、`grade 仍为 A`（幂等正确、值按预期不变）是**肯定断言**，不是未解决问题；`null` 须排除 API 原样回显（如 `xxx:null` 是接口返回而非缺陷）。这类经核实正确的 PASS 走白名单逐条登记依据豁免，**不得为消误报而放宽词表/阈值**。
- 真正自动三层一致、证据干净、无遗留问题，才允许 PASS。

## 1.6 执行顺序与轮次

1. 第 1 轮：P0 全量 → P1 → P2；每模块跑完立刻小结（通过/失败/可疑）
2. 失败分类：产品缺陷（录 DEF）/ 脚本问题（**记 SCRIPT_FAIL**，修 lib 重跑，绝不记 FAIL）/ 环境阻塞（权限·数据·定时任务，录 BLOCKED + pending 条件）
3. 第 2+ 轮：只重跑「待复核 / 脚本失败 / 修了缺陷后的回归」，round+1
4. 探针脚本（`_probe_*.mjs`）：为单个疑点专门写，找根因用，产出不改变用例状态，只补充证据

## 1.7 断点续跑与崩溃恢复（进度保全）

**核心原则：进度即文件。** 一切中间产物（结果 JSONL、截图、台账、状态快照）当轮落盘，不依赖会话内存——模型请求失败、会话重启、进程崩溃都只丢"正在跑的这一条"，不丢已完成的历史。

1. **runner 必须支持续跑参数**：`--only TC-XXX-001,TC-YYY-002`（只跑指定用例）、`--redo`（已完成也重跑出新一轮）；没有这两个参数的 runner 不合格
2. **断点检测算法**（每次续跑前必做）：
   ```
   已完成 = 读 api_results.jsonl，每个 id 取最大 round 的最后一行
   待跑   = 用例全集 − 已完成（BLOCKED 也算已完成，除非 pending 条件已满足）
   差集非空 → 带 --only 跑差集；空 → 进入汇总/报告阶段
   ```
3. **回合开工先对账**：每个新回合（或每次续接）先查三样——job_list（有没有跑完没收的后台任务）、api_results.jsonl（跑到哪了）、ledger.json（造了什么没删）；先对账再干活，禁止凭记忆重跑已完成的用例
4. **长批次后台化**：预计 >2 分钟的批次用后台任务执行（如 harness 的 run_in_background + job_output），回合中断不杀进程；心跳进度写 state.json（当前模块/第几条/待跑集合），崩溃后任何会话可据此重建上下文
5. **阶段小结**：每完成一个模块/一轮，给用户一句进度小结（已跑 X/Y、发现 Z 个缺陷、预计还需多久）——用户随时问"什么时候出结果"都有答案
6. **造数幂等**：造数函数带随机后缀天然防撞；续跑用例若上次造数未清理，先查台账避免重复造（同一用例的旧数据复用或先删再造）
