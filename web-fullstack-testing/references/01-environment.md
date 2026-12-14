# 阶段 0：测试工具环境检测

## 0.1 一键检测脚本模板（Python）

```python
# -*- coding: utf-8 -*-
"""env_check.py — 测试前置工具链检测。逐项打印 OK/MISSING，缺失项给安装命令。"""
import importlib, os, shutil, socket, subprocess, sys, json

BASE = os.environ.get('TEST_BASE', 'http://<被测系统地址>')  # 被测系统（或启动时 TEST_BASE=http://ip:port 传入）
DB   = dict(host='<DB主机>', port=3306, user='<只读账号>', password='<只读密码>', db='<库名>')

def check(name, fn):
    try:
        info = fn()
        print('OK      %s %s' % (name, info or ''))
        return True
    except Exception as e:
        print('MISSING %s -> %s' % (name, e))
        return False

results = {}
# 1) Python 与库
results['python'] = check('python>=3.10', lambda: sys.version.split()[0] if sys.version_info >= (3, 10) else (_ for _ in ()).throw(RuntimeError(sys.version)))
for lib, hint in [('requests', 'pip install requests'), ('docx', 'pip install python-docx'),
                  ('openpyxl', 'pip install openpyxl'), ('pymysql', 'pip install pymysql')]:
    results[lib] = check(lib, lambda l=lib: importlib.import_module(l).__version__ if hasattr(importlib.import_module(l), '__version__') else '')
# 2) 后端可达
def backend():
    import requests; r = requests.get(BASE + '/api/health', timeout=5)
    assert r.status_code < 500, 'HTTP %s' % r.status_code
    return 'HTTP %s' % r.status_code
results['backend'] = check('backend /api/health', backend)
# 3) 浏览器
def browser():
    # 不假设浏览器路径：先看用户已有的（默认 %LOCALAPPDATA%/ms-playwright，
    # 或已有 PLAYWRIGHT_BROWSERS_PATH 指向的隔离目录），能用就用用户的；
    # 都没有 → 征得同意后装到隔离目录，并在运行脚本里以环境变量方式传路径（禁止 setx 写死）
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True); b.close()
    return 'chromium ok'
results['browser'] = check('headless chromium', browser)  # 失败: pip install playwright && playwright install chromium
# 4) 数据库（只读）
def dbconn():
    import pymysql; c = pymysql.connect(**DB, connect_timeout=5)
    cur = c.cursor(); cur.execute('SELECT @@version, @@time_zone, @@global.time_zone')
    v = cur.fetchone(); cur.execute('SHOW TABLES'); tables = [r[0] for r in cur.fetchall()]
    c.close(); assert tables, 'no tables visible'
    return '%s tz=%s tables=%d' % (v[0], v[1], len(tables))
results['db'] = check('mysql read-only', dbconn)
# 5) 测试账号（逐个试登录）
def login_ok(path, body):
    import requests; r = requests.post(BASE + path, json=body, timeout=5); return r.status_code
# results['accounts'] = check('login admin/user', ...)
# 6) 输出目录
for d in ('results', 'ui_shots', 'impl', 'tmp'):
    os.makedirs(d, exist_ok=True)
results['dirs'] = True
bad = [k for k, v in results.items() if not v]
print('\nSUMMARY: %d/%d OK; missing: %s' % (len(results) - len(bad), len(results), bad or 'none'))
sys.exit(1 if bad else 0)
```

## 0.2 装机前全局复用扫描（先扫后装，装任何工具链前必跑）

本机可能已有完全可用的工具链（本项目早前或其它 AI 会话装过）。**缺什么先扫全机再谈装**，扫描结果报给用户：「已有什么/能复用什么/为什么还要装」。复用优先级：版本一致直接用 > 把包版本对齐到已有浏览器 > 确需新特性才下载新份。

```powershell
# 复用扫描（pwsh，装 playwright/浏览器前先跑这一段）
npm ls playwright -g 2>$null                          # npm 全局包
Get-ChildItem .\node_modules\playwright\package.json -ErrorAction SilentlyContinue | ForEach-Object { "本地包: " + (Get-Content $_.FullName -Raw | ConvertFrom-Json).version }
python -m pip show playwright 2>$null | Select-String "^Version"   # pip 包
"PLAYWRIGHT_BROWSERS_PATH=$env:PLAYWRIGHT_BROWSERS_PATH"
Get-ChildItem "$env:LOCALAPPDATA\ms-playwright" -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name   # 默认缓存（chromium-<修订号>）
Get-ChildItem .\pw\browsers, .\browsers -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name           # 项目内隔离目录
# 向上 3 级目录里找项目内隔离目录/本地包（CWD 相对探测的补盲——别的会话装在别处就靠这段）
$p = (Get-Location).Path; 1..3 | ForEach-Object { $p = Split-Path $p -Parent; Get-ChildItem "$p\pw\browsers", "$p\browsers", "$p\node_modules\playwright" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName }
(Get-Command mysql -ErrorAction SilentlyContinue).Source; node -v; python -V   # 运行时与 DB 客户端
```

- **复用判定**：浏览器缓存目录（如 `chromium-1187`）与 playwright 包版本一一锁定（1187 ↔ 1.55.0）。新会话装包时 **pin 到与已有浏览器匹配的版本**（或直接用同机已装好的那个包版本），再设 `PLAYWRIGHT_BROWSERS_PATH` 指过去 = 零下载
- **多会话共享**：所有会话统一同一 playwright 版本 + 同一 `PLAYWRIGHT_BROWSERS_PATH`，全机只留一份浏览器（几百 MB），不随测试次数增长
- **确需新装**：版本对不齐（业务必须新特性）才下载新修订号，装隔离目录并登记；旧版本不再用时可问用户后清理（`npx playwright uninstall` 或删旧 `chromium-*` 目录）
- **扫描为空 ≠ 机器上没有**：playwright 下载是「临时目录解压完成后才落进缓存目录」，下载中途取消不会留半成品；且上面的项目目录探测是 CWD 相对的，别处装的东西探不到。扫空时**先问用户**「本机是否已有 playwright/浏览器缓存（在哪个目录）/系统 Chrome」，拿到线索再复用；确认没有才二选一：下载新份，或用系统 Chrome（`channel="chrome"` 同样零下载复用，报告中注明与捆绑内核的差异）

### 0.2.1 解释器与浏览器一致性发现 + 环境台账（换机自适应，禁止写死）

0.2 扫到资产后还须定「**用哪个解释器检测/执行**」与「**浏览器版本配对**」，否则新会话仍会「扫不出」：agent 默认可能用自带 bundled Python（仅 openpyxl/docx），而用户 pip 装到系统 Python，二者包不互通。用 `templates/discover_env_template.py` 在**运行时发现**并写本机台账 `results/env.json`（gitignore）：

1. **解释器**：候选 `TEST_PYTHON` 环境变量 > PATH 的 python/python3 > 项目 venv(./.venv、./venv) > 当前 sys.executable；逐个 subprocess 探 `import playwright/requests/pymysql`，选**第一个齐备**者（UI 轮至少要有 playwright）。选中绝对路径记 `env.json.python_executable`。**0.1 env_check 与所有 impl/探针脚本一律用该解释器运行**，不假设 bundled。
2. **浏览器配对**：候选 `PLAYWRIGHT_BROWSERS_PATH` > 默认缓存(%LOCALAPPDATA%/ms-playwright) > 隔离目录(./pw/browsers、./browsers 及向上 3 级)；读其中 `chromium-<rev>` 与选中解释器 playwright 的期望 rev。**一致**→运行时设 `PLAYWRIGHT_BROWSERS_PATH` 指过去复用（零下载）；**不一致**→经同意 pin playwright 到匹配 rev 的版本或下载匹配 rev（`browser_action=pin-or-download`）。
3. **台账优先**：新会话先读 `results/env.json`；路径仍有效→直接复用解释器+浏览器+版本；失效→重跑 discover。**技能文件不写任何绝对路径、不 setx**；env.json 只存本机发现值。
4. 运行：`python templates/discover_env_template.py --workdir <工作根>`；打印解释器/playwright 版本/浏览器目录/rev 配对/动作/missing，并写台账。

## 0.3 缺件处置

| 缺失 | 处置 |
|---|---|
| playwright / chromium | **先征得用户同意再装**（见下方环境变更纪律）；装不了 → 降级为 API+DB 双层并注明，UI 维度标阻塞 |
| 数据库账号 | 向用户申请**只读**账号；拿不到 → DB 层标阻塞，报告中注明「未做数据层核对」 |
| 测试账号 | 向用户要；只有管理员时，越权类用例（P0）标阻塞，不得伪造低权限账号绕过 |
| 后端不可达 | 停下问用户（地址错/服务挂/防火墙），不要盲试其他端口 |

## 0.4 目录结构约定

```
工作根/
├─ impl/            执行脚本（lib.mjs / core.mjs / run_XX.mjs / 探针 _probe_*.mjs）
├─ results/         api_results.jsonl（逐条执行记录）+ ledger.json（对象台账）+ case_notes.json（人工复核）
├─ ui_shots/        截图（TC-编号-视图.png + _probe 专项图）
├─ 交付文档/        报告 docx / 明细 xlsx / AC矩阵 csv
└─ tmp/             临时脚本（可整体删除）
```

## 0.5 环境变更纪律（装任何东西必读）

往用户机器安装任何软件/库/内核（playwright、浏览器内核、python 包等）属于**环境变更**，规则：

1. **先问后装**：明确告知「要装什么、多大、装在哪」并征得同意；用户没答复不装（宁可降级标阻塞）
2. **隔离目录**：装在工作根下专用目录（如 `pw\`）或用户指定位置，不装全局、不碰用户已有环境
3. **登记位置**：装完记入环境台账（装了什么/版本/绝对路径/何时/经谁授权），报告数据安全章节附一份
4. **路径不写死**：浏览器内核位置每个 agent/用户环境不同——运行时用 `PLAYWRIGHT_BROWSERS_PATH` 环境变量传入（或先探测用户已有安装并复用），**禁止 setx/写死任何人的目录**
5. **清理不碰**：测试结束的清理范围=测试数据与本次产物；**用户授权安装的工具永不自动删除**，用户问「要不要卸载」时单独征求意见后再动

## 0.6 账号与凭据纪律

- 凭据放环境变量或 `results/env.json`（gitignore），不硬编码进脚本
- 先探明角色矩阵：至少 管理员 + 普通用户 + 低权限用户 各一（按被测系统实际角色对应，如教学系统=管理员/教员/学员）；每个角色能进哪些菜单先走一遍录下来（后续越权用例的基线）
