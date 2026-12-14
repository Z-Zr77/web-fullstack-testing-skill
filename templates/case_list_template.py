# -*- coding: utf-8 -*-
"""
用例清单 skeleton 生成器（通用，无业务写死）。
产出符合 web-fullstack-testing 技能列契约的 xlsx，可直接过设计期门禁 O：
  python case_list_template.py [输出路径.xlsx]
默认输出 ./用例清单_模板.xlsx。

列契约（用例清单 sheet，门禁 O 强制）：
  用例编号(TC-<模块>-<两位序号>, 须匹配 TC-[A-Z]+-\\d+) / 用例名称 / 优先级(P0-P2) /
  类型(功能/边界/安全/兼容/一致性/性能/端到端) / 验证层级 / 前置条件 / 执行步骤 /
  预期结果 / 关联功能点 / 关联AC / 降级理由
验证层级规则：有前端页面的 功能/边界/一致性/兼容/端到端 用例必须 UI+API+DB；
  API+DB / 仅API 仅限确无页面者(纯接口/性能/安全/定时任务)，且须在「降级理由」列
  及 results/design_downgrades.json 逐条写明依据，否则门禁 O FAIL。
"""
import sys
import io
from collections import Counter

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

CASE_HEADERS = ["用例编号", "用例名称", "优先级", "类型", "验证层级",
                "前置条件", "执行步骤", "预期结果", "关联功能点", "关联AC", "降级理由"]

# 示例行（占位，正式使用时替换/删除）：一条三层功能 + 一条豁免安全
EXAMPLE_ROWS = [
    ["TC-DEMO-010", "[F-01] 示例：主流程（三层）", "P0", "功能", "UI+API+DB",
     "系统已启动；测试账号有效", "1.打开页面 2.操作 3.抓包 4.查库",
     "UI 呈现正确；API code=200；DB 落库一致", "F-01", "AC-001", ""],
    ["TC-DEMO-020", "[F-02] 示例：纯接口安全探针（豁免）", "P0", "安全", "仅API",
     "已获取 token", "1.构造越权请求 2.断言拒绝",
     "越权被拒(403/401)，不泄露数据", "F-02", "AC-002",
     "纯接口安全探针，无前端页面，故仅API（须在 design_downgrades.json 登记）"],
]

AC_HEADERS = ["AC编号", "AC原文", "覆盖用例", "状态", "说明"]
ENV_HEADERS = ["类别", "内容", "说明"]
ENV_ROWS = [
    ["系统地址", "前端 http://<host>:<port>（/api 代理到后端）", "响应结构按被测系统实际探明（示例：{code,message,data,success} 包裹式）"],
    ["账号", "<admin/teacher/student 及密码>", "默认密码未改须列为安全发现"],
    ["DB 约定", "专用只读账号（SHOW/SELECT），禁用 root 直连", "正式环境须 DBA 审计；root 只读也须注明"],
    ["测试数据", "造数对象命名带测试前缀 + 随机后缀（前缀为项目约定，默认 t111_，冷启动检查点 A 确认）", "只动自建数据，测试后清理，入台账"],
    ["可造数假设", "可创建/清理测试对象；可上传带测试前缀的文件", "写操作在正式执行轮，探索阶段不写"],
    ["时间口径", "应用写库时区 / 前端展示时区", "待验证，时区一致性探针"],
    ["认证", "Authorization: Bearer {jwt}；算法/exp", "payload 字段、role 来源"],
    ["降级说明", "受环境限制无法实测项 → 走查/访谈/本地模拟", "报告中如实注明，不装作测过"],
]


def _style_header(ws, ncol):
    fill = PatternFill("solid", fgColor="4472C4")
    for c in range(1, ncol + 1):
        cell = ws.cell(row=1, column=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"


def build(path):
    wb = openpyxl.Workbook()

    ws = wb.active
    ws.title = "用例清单"
    ws.append(CASE_HEADERS)
    for r in EXAMPLE_ROWS:
        ws.append(r)
    _style_header(ws, len(CASE_HEADERS))
    widths = [16, 34, 8, 10, 14, 24, 30, 34, 12, 14, 30]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # 统计（从用例清单数据算，无硬编码）
    st = wb.create_sheet("统计")
    st.append(["维度", "值", "数量"])
    data = EXAMPLE_ROWS
    for dim, idx in [("按模块", 0), ("按优先级", 2), ("按类型", 3), ("按验证层级", 4)]:
        cnt = Counter()
        for r in data:
            key = r[idx]
            if dim == "按模块":
                key = str(key).split("-")[1] if "-" in str(key) else key
            cnt[key] += 1
        for k, v in cnt.items():
            st.append([dim, k, v])
    st.append(["合计", "", len(data)])
    _style_header(st, 3)

    ac = wb.create_sheet("AC覆盖矩阵")
    ac.append(AC_HEADERS)
    ac.append(["AC-001", "<验收标准原文>", "TC-DEMO-010", "未执行", ""])
    ac.append(["AC-002", "<验收标准原文>", "TC-DEMO-020", "未执行", ""])
    _style_header(ac, len(AC_HEADERS))

    env = wb.create_sheet("环境假设与降级说明")
    env.append(ENV_HEADERS)
    for r in ENV_ROWS:
        env.append(r)
    _style_header(env, len(ENV_HEADERS))

    note = wb.create_sheet("使用说明")
    for line in [
        ["本文件为用例清单 skeleton，正式使用请替换示例行并补齐全部 AC/用例。"],
        ["用例编号必须 TC-<模块>-<两位序号>（匹配 selfcheck 默认正则 TC-[A-Z]+-\\d+），不得省略 TC- 前缀。"],
        ["验证层级：有界面的 功能/边界/一致性/兼容/端到端 用例必须 UI+API+DB。"],
        ["API+DB/仅API 仅限确无页面者，须在「降级理由」列 + results/design_downgrades.json 逐条写依据。"],
        ["检查点 A 执行前先跑：python impl/selfcheck.py --design-only [--cases 本文件]，门禁 O 不过不许进入执行。"],
        ["交付物须含：功能点来源、AC 追溯、优先级、预期、验证层级 + 三层覆盖统计 + 环境假设。"],
    ]:
        note.append(line)
    note.column_dimensions["A"].width = 100

    wb.save(path)
    print("已生成用例清单模板:", path)
    print("示例用例 %d 条；请替换示例、补齐 AC 与用例后跑 selfcheck --design-only。" % len(data))


if __name__ == "__main__":
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    except Exception:
        pass
    out = sys.argv[1] if len(sys.argv) > 1 else "用例清单_模板.xlsx"
    build(out)
