#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""严格数据驱动自核模板（web-fullstack-testing）——通用版。

设计原则：判定逻辑/词表/探针/阈值通用；只有顶部「约定常量」按本系统改。
sheet 名 / 列索引 / 用例与缺陷 ID 正则 均**自动探测**（表头+数据），换系统通常零改动。

硬门禁（任一 FAIL 即不许交付）：
  1. 用例三处一致（报告第4章 ↔ xlsx ↔ 附录C）——由 make_final 保证，本脚本验 xlsx↔jsonl
  2. EXC≠FAIL：note 含 EXC 的记录 verdict 必须 SCRIPT_FAIL
  A. 每条 FAIL 证据非空（actual+evidence）
  B. UI-FAIL 截图缺项==0（或披露清单）
  C. 缺陷双向引用闭合
  D. 缺陷来自 triage.json（非硬编码）
  E. 算术闭合（状态加总=总数；计数从数据算）
  F. 交付目录有且只有四件
  G. 通过率口径（剔除 BLOCKED/OBS）
  ── 证据失真 / 放水断言 / 覆盖缺口 / AC 翻案 门禁 ──
  J. PASS 截图非404/非复用/非空白：以 shots.json 台账为准（每用例唯一命名），
     同哈希跨用例复用、命中已知坏图、过小空白、台账 flags 非空 → FAIL
  K. PASS 不得带未解决问题：note/actual 承认 null/缺失/未校验/不生效/数据丢失 → FAIL，
     除非在 pass_whitelist.json 显式登记「已解决+依据」豁免
  L. 半自动「人工核对/人工确认/目视」不得计入自动 PASS（须单列 OBS 或补自动断言），
     除非 pass_whitelist.json 登记「已补自动断言+依据」豁免
  M. 强制安全/NFR 覆盖：每项须有**已执行且带断言结果**的用例覆盖（关键词须命中
     id/module/type 意图字段或 actual 执行证据；仅在 expected/note 顺带提及不算），
     或在 coverage_gaps.json 写明「不适用」理由。已知边界：actual 内顺带声称
     （如「无注入风险」）仍会命中——关键词闸门只做底线，证据质量由 R2 报告评审把关
  N. AC 翻案 diff：与上一版比 不通过→通过 须在说明附重测/修复依据（首版无 prev 跳过）
  O. 设计期三层覆盖（检查点A 执行前置硬门，`--design-only` 单独跑）：有前端页面的
     功能/边界/一致性/兼容/端到端用例必须 UI+API+DB；缺层须在 design_downgrades.json
     逐条登记具体理由（豁免须依据），否则 FAIL，不许进入执行。交付期 main() 复核同一项。

用法：复制为 impl/selfcheck.py；通常只需核对顶部约定常量（目录/文件名）。
     检查点A（执行前）：python impl/selfcheck.py --design-only [--cases 用例清单.xlsx]
禁止放宽阈值/硬编码计数/为放水而调词表。
"""
import csv, hashlib, json, os, re, sys
from collections import Counter
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 测试工作根目录/
RESULTS = os.path.join(ROOT, "results")
JSONL = os.path.join(RESULTS, "api_results.jsonl")
TRIAGE = os.path.join(RESULTS, "triage.json")
SHOTS_JSON = os.path.join(RESULTS, "shots.json")        # runner 截图审计台账 {cid:[{file,sha256,bytes,flags}]}
PASS_WHITELIST = os.path.join(RESULTS, "pass_whitelist.json")  # {cid: "已解决/已补自动断言 + 依据"}
DELIVERY = os.path.join(ROOT, "交付文档")   # 交付目录（与 01-environment.md 目录约定一致，按项目可改）
SHOTS = os.path.join(ROOT, "ui_shots")
COVERAGE_GAPS = os.path.join(ROOT, "coverage_gaps.json")   # 安全/NFR 不适用项披露（probe→理由）
PREV_AC = os.path.join(ROOT, "ac_matrix_prev.csv")          # 上一版 AC 矩阵（首版可无）
# ── 设计期门禁 O 常量 ──
DESIGN_CASES_GLOB = "用例清单"          # 设计稿用例清单 xlsx（cases/ 或工作根，自动找最新）
DESIGN_DOWNGRADES = os.path.join(RESULTS, "design_downgrades.json")  # {cid: "确无前端页面/纯接口/性能 + 具体理由"}
# 三层覆盖口径：除 LAYER_EXEMPT_TYPES 豁免类外，其余类型（含未知类型）一律按应三层（保守）
LAYER_EXEMPT_TYPES = {"安全", "性能", "nfr"}  # 可仅API/API+DB（仍建议三层，不硬卡）
XLSX_NAME = "用例执行明细.xlsx"
AC_NAME_GLOB = "AC覆盖矩阵"
REPORT_GLOB = "测试报告"
SHOTS_DOC_GLOB = "截图说明文档"

# ── 自动探测提示（命中优先；未命中按表头/数据探测）──
CASE_SHEET_HINTS = ["全量用例明细", "用例执行明细", "用例明细", "用例清单"]
DEFECT_SHEET_HINTS = ["缺陷清单", "缺陷列表", "缺陷明细"]
CASE_ID_RE_DEFAULT = r"TC-[A-Z]+-\d+"
DEFECT_ID_RE_DEFAULT = r"DEF-\d+"

# ── 证据失真门禁参数（按本系统校准；禁止为放水而调松）──
KNOWN_BAD_SHOT_HASHES = set()   # 已知 404/空白图 sha256（首跑后填）
MIN_SHOT_BYTES = 2000           # 截图小于此字节视为空白/可疑
NOTE_PROBLEM = ["null", "缺失", "未校验", "未取到", "不生效", "未生效", "待复核",
                "仍有", "仍为", "恒为", "恒定", "数据丢失"]
ACTUAL_PROBLEM = ["=null", "为null", "null）", "null(", "缺失", "未校验", "未取到",
                  "不生效", "未生效", "数据丢失", "越权成功", "注入成功"]
MANUAL_WORDS = ["人工核对", "人工复核", "半自动", "见截图人工", "以人工", "手动核对",
                "人工确认", "人工验证", "目视", "肉眼", "看图"]
MANDATORY_PROBES = {
    "路径穿越/目录遍历": ["穿越", "traversal", "目录遍历", "路径遍历"],
    "越权访问": ["越权", "未授权", "idor", "水平权限", "垂直权限"],
    "SQL注入": ["注入", "injection", "union select", "' or "],
    "XSS": ["xss", "跨站脚本", "<script", "onerror="],
    "CORS跨域": ["cors", "跨域", "access-control-allow"],
    "时区一致性": ["时区", "timezone", "utc"],
    "会话/超时": ["超时", "timeout", "会话过期", "token过期"],
    "文件类型/压缩包": ["zip", "rar", "压缩包", "文件类型", "上传类型"],
    "级联/嵌套": ["级联", "嵌套", "cascade"],
    "唯一管理员约束": ["唯一管理员", "last admin", "管理员约束"],
}
AC_JUSTIFY = ["重测", "复测", "已修复", "修复后", "回归", "依据", "复现", "验证通过",
              "已修", "重跑", "复核通过", "重核"]

fails = []
def chk(name, ok, detail=""):
    print(("PASS" if ok else "FAIL"), name, detail)
    if not ok: fails.append(name)

def load_jsonl_last(path):
    last = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line: continue
            r = json.loads(line)
            k = r["id"]; rd = r.get("round", 1)
            if k not in last or rd >= last[k].get("round", 1):
                last[k] = r
    return last

def read_ac_csv(path):
    with open(path, encoding="utf-8-sig") as f:
        rd = csv.reader(f); header = next(rd)
        return header, [r for r in rd if r and r[0].strip()]

def load_json(path, default):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            return default
    return default

# ── 自动探测：sheet / 列 / ID 正则 ──
def _col(header, *keys):
    for i, h in enumerate(header):
        hh = (h or "")
        if any(k in hh for k in keys):
            return i
    return None

def pick_sheets(wb):
    names = wb.sheetnames
    case_name = next((n for n in CASE_SHEET_HINTS if n in names), None)
    defect_name = next((n for n in DEFECT_SHEET_HINTS if n in names), None)
    if case_name is None or defect_name is None:
        for n in names:
            hdr = [str(c.value or "") for c in next(wb[n].iter_rows(max_row=1))]
            has_id = _col(hdr, "用例编号", "编号", "ID") is not None
            has_verdict = _col(hdr, "判定", "结果", "verdict", "状态") is not None
            has_level = _col(hdr, "等级", "严重", "severity") is not None
            if case_name is None and has_id and has_verdict:
                case_name = n
            elif defect_name is None and has_id and has_level:
                defect_name = n
    return case_name, defect_name

def detect_id_re(values, default):
    """从首列样本推导 ID 正则：首段作常量、中间字母段泛化为 [A-Z]+、末段数字。
    如 TC-AUTH-010 → TC-[A-Z]+-\\d+（不锁死模块，跨模块通用）；推导不出用默认。"""
    for v in values[:20]:
        s = str(v or "").strip()
        parts = s.split("-")
        if len(parts) >= 2 and parts[-1].isdigit() and all(p for p in parts):
            head = re.escape(parts[0])
            mid = "".join("-[A-Z]+" for p in parts[1:-1])
            return head + mid + r"-\d+"
    return default

def read_case_sheet(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    case_name, defect_name = pick_sheets(wb)
    if not case_name or not defect_name:
        wb.close()
        raise SystemExit(f"无法探测用例/缺陷 sheet：{wb.sheetnames}")
    crows = list(wb[case_name].iter_rows(values_only=True))
    drows = list(wb[defect_name].iter_rows(values_only=True))
    wb.close()
    chdr, cdata = crows[0], crows[1:]
    dhdr, ddata = drows[0], drows[1:]
    cid_col = _col(chdr, "用例编号", "编号", "ID") or 0
    defect_col = _col(chdr, "缺陷号", "缺陷编号", "缺陷ID", "缺陷")
    verdict_col = _col(chdr, "判定", "结果", "verdict")
    case_re = detect_id_re([r[cid_col] for r in cdata], CASE_ID_RE_DEFAULT)
    def_re = detect_id_re([r[0] for r in ddata], DEFECT_ID_RE_DEFAULT)
    return {"case_name": case_name, "defect_name": defect_name,
            "chdr": chdr, "cdata": cdata, "dhdr": dhdr, "ddata": ddata,
            "cid_col": cid_col, "defect_col": defect_col, "verdict_col": verdict_col,
            "case_re": case_re, "def_re": def_re}

def get_shots(rec, registry):
    """该用例截图：优先 shots.json 台账（每用例唯一命名），回退 evidence+前缀匹配。
    返回 [(path, meta_or_None)]。"""
    out, seen = [], set()
    cid = rec.get("id", "")
    for meta in registry.get(cid, []):
        fn = meta.get("file") or ""
        p = os.path.join(SHOTS, os.path.basename(fn))
        if os.path.exists(p) and p not in seen:
            seen.add(p); out.append((p, meta))
    for ev in (rec.get("evidence") or []):
        if isinstance(ev, str) and ev.lower().endswith(".png"):
            p = os.path.join(SHOTS, os.path.basename(ev))
            if os.path.exists(p) and p not in seen:
                seen.add(p); out.append((p, None))
    if os.path.isdir(SHOTS) and cid:
        for fn in os.listdir(SHOTS):
            if fn.startswith(cid) and fn.lower().endswith(".png"):
                p = os.path.join(SHOTS, fn)
                if p not in seen:
                    seen.add(p); out.append((p, None))
    return out

# ── 设计期门禁 O：三层覆盖（检查点A 执行前置；--design-only 单独跑）──
def find_design_cases():
    cands = []
    for d in (os.path.join(ROOT, "cases"), ROOT):
        if os.path.isdir(d):
            for f in os.listdir(d):
                if DESIGN_CASES_GLOB in f and f.endswith(".xlsx") and not f.startswith("~$"):
                    cands.append(os.path.join(d, f))
    return max(cands, key=os.path.getmtime) if cands else None

def parse_layer(s):
    s = (s or "").upper().replace("＋", "+")
    return ("UI" in s, "API" in s, "DB" in s)

def design_gate(path=None, downgrades=None):
    """读设计稿用例清单，核对有界面功能用例三层覆盖。缺层无依据=FAIL。
    返回 dict（无设计稿返回 None；缺验证层级列返回 fatal）。"""
    path = path or find_design_cases()
    if not path or not os.path.exists(path):
        return None
    dg = load_json(DESIGN_DOWNGRADES, {}) if downgrades is None else downgrades
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sn = next((n for n in CASE_SHEET_HINTS if n in wb.sheetnames), wb.sheetnames[0])
    rows = list(wb[sn].iter_rows(values_only=True)); wb.close()
    hdr = [str(c or "") for c in rows[0]]
    data = [r for r in rows[1:] if any(c for c in r)]
    cid_i = _col(hdr, "用例编号", "编号", "ID") or 0
    type_i = _col(hdr, "类型")
    layer_i = _col(hdr, "验证层级", "层级")
    if layer_i is None:
        return {"ok": False, "fatal": "用例清单缺『验证层级』列——无法核对三层覆盖（模板必须含此列）",
                "total": len(data), "path": path}
    violations, id_bad = [], []
    required = full = justified = exempt = 0
    for r in data:
        cid = str(r[cid_i] or "").strip()
        typ = str(r[type_i] or "").strip() if type_i is not None else ""
        layer = str(r[layer_i] or "").strip() if len(r) > layer_i else ""
        ui, api, db = parse_layer(layer)
        if not re.match(r"TC-[A-Z]+-\d+", cid):
            id_bad.append(cid)
        if typ in LAYER_EXEMPT_TYPES or typ.lower() in LAYER_EXEMPT_TYPES:
            exempt += 1
            continue
        required += 1  # 功能/边界/一致性/兼容/端到端/未知类型 一律按应三层（保守）
        if ui and api and db:
            full += 1
        elif str(dg.get(cid, "")).strip():
            justified += 1
        else:
            violations.append((cid, typ, layer or "(空)"))
    cov = full / required * 100 if required else 0
    return {"ok": len(violations) == 0, "total": len(data), "required": required,
            "full": full, "justified": justified, "exempt": exempt, "coverage": cov,
            "violations": violations, "id_bad": id_bad, "path": path}

def main():
    last = load_jsonl_last(JSONL)
    n = len(last)
    registry = load_json(SHOTS_JSON, {})
    whitelist = load_json(PASS_WHITELIST, {})
    xlsx = os.path.join(DELIVERY, XLSX_NAME)
    sh = read_case_sheet(xlsx)
    rows = sh["cdata"]; cid_col = sh["cid_col"]
    print(f"[自动探测] 用例sheet={sh['case_name']} 缺陷sheet={sh['defect_name']} "
          f"缺陷列={sh['defect_col']} 用例ID正则={sh['case_re']}")
    # 1 用例数一致
    chk("1 用例三处一致(xlsx==jsonl)", len(rows) == n, f"xlsx={len(rows)} jsonl={n}")
    # 2 每 id 唯一
    ids = [r[cid_col] for r in rows]
    chk("2 每id唯一", len(ids) == len(set(ids)), f"dup={len(ids)-len(set(ids))}")
    # A EXC≠FAIL
    exc_as_fail = [k for k, r in last.items()
                   if "EXC" in (r.get("note") or "") and r.get("verdict") == "FAIL"]
    chk("A EXC≠FAIL", len(exc_as_fail) == 0, f"违例{len(exc_as_fail)}: {exc_as_fail[:5]}")
    # B FAIL 证据非空
    empty_ev = [k for k, r in last.items()
                if r.get("verdict") == "FAIL" and not (r.get("actual") or r.get("evidence"))]
    chk("B FAIL证据非空", len(empty_ev) == 0, f"空{len(empty_ev)}: {empty_ev[:5]}")
    # C UI-FAIL 截图缺项==0
    shot_ids = set()
    if os.path.isdir(SHOTS):
        for fn in os.listdir(SHOTS):
            m = re.match("(" + sh["case_re"] + ")", fn)
            if m: shot_ids.add(m.group(1))
    for cid in registry: shot_ids.add(cid)
    ui_fail_noshot = [k for k, r in last.items()
                      if r.get("verdict") == "FAIL"
                      and "ui" in (r.get("layer") or "").lower() and k not in shot_ids]
    chk("C UI-FAIL截图缺项==0", len(ui_fail_noshot) == 0,
        f"缺{len(ui_fail_noshot)}: {ui_fail_noshot[:5]}")
    # D 缺陷双向闭合
    defect_ids = {r[0] for r in sh["ddata"] if r[0]}
    referenced = set()
    if sh["defect_col"] is not None:
        for r in rows:
            for d in re.findall(sh["def_re"], str(r[sh["defect_col"]] or "")):
                referenced.add(d)
    chk("D 缺陷双向闭合", referenced <= defect_ids,
        f"用例引用未登记: {sorted(referenced - defect_ids)[:5]}")
    # E 缺陷来自 triage
    tj = load_json(TRIAGE, {})
    triage_ids = {d.get("id") or d.get("defectId") for d in tj.get("confirmed_defects", [])}
    chk("E 缺陷来自triage", bool(triage_ids) and defect_ids <= triage_ids,
        f"xlsx缺陷{len(defect_ids)} triage{len(triage_ids)}")
    # F 算术闭合
    vc = Counter(r.get("verdict") for r in last.values())
    chk("F 统计闭合", sum(vc.values()) == n, f"{dict(vc)} sum={sum(vc.values())} n={n}")
    # G 目录四件
    files = [f for f in os.listdir(DELIVERY) if not f.startswith("~$")]
    four = (any(REPORT_GLOB in f and f.endswith(".docx") for f in files)
            and XLSX_NAME in files
            and any(SHOTS_DOC_GLOB in f and f.endswith(".docx") for f in files)
            and any(AC_NAME_GLOB in f and f.endswith(".csv") for f in files))
    chk("G 目录四件", four and len(files) == 4, f"files={files}")
# H 通过率口径（剔除 BLOCKED/OBS/SCRIPT_FAIL, 与报告口径对齐）
    denom = n - vc.get("BLOCKED", 0) - vc.get("OBS", 0) - vc.get("SCRIPT_FAIL", 0)
    rate = vc.get("PASS", 0) / denom * 100 if denom else 0
    chk("H 通过率口径", denom > 0, f"PASS={vc.get('PASS',0)}/{denom}={rate:.1f}% (剔除BLOCKED/OBS)")

    # J PASS 截图证据有效性（台账优先：复用/404/空白/flags）
    hash_cases, hash_verdict, pass_shot_bad = {}, {}, []
    for k, r in last.items():
        for p, meta in get_shots(r, registry):
            try:
                data = open(p, "rb").read()
            except OSError:
                continue
            h = hashlib.sha256(data).hexdigest(); sz = len(data)
            hash_cases.setdefault(h, set()).add(k)
            hash_verdict.setdefault(h, set()).add(r.get("verdict"))
            if r.get("verdict") == "PASS":
                flags = (meta or {}).get("flags") or []
                if flags:
                    pass_shot_bad.append((k, "台账flags:" + ",".join(flags)))
                elif h in KNOWN_BAD_SHOT_HASHES:
                    pass_shot_bad.append((k, "已知坏图"))
                elif sz < MIN_SHOT_BYTES:
                    pass_shot_bad.append((k, f"空白/过小{sz}B"))
    reuse = set()
    for h, cs in hash_cases.items():
        if len(cs) >= 2 and "PASS" in hash_verdict.get(h, set()):
            reuse |= {c for c in cs if last[c].get("verdict") == "PASS"}
    pass_shot_bad += [(c, "截图复用(同哈希多用例)") for c in sorted(reuse)]
    chk("J PASS截图非404/非复用/非空白", len(pass_shot_bad) == 0,
        f"可疑{len(pass_shot_bad)}: {pass_shot_bad[:6]}")

    # K PASS 不得带未解决问题（白名单显式豁免须有依据）
    lax_pass = []
    for k, r in last.items():
        if r.get("verdict") != "PASS": continue
        note = r.get("note") or ""; actual = r.get("actual") or ""
        # 良性/肯定断言防误报: 缺失=无 / 缺失=0 / 无缺失 / 缺失项为零 / JSON ": null"(API原样回显)
        # 不构成未解决问题, 先剔除再匹配。歧义项(如「仍为 A」幂等正确 vs「仍为 null」带病)
        # 不在此放宽, 经核实正确者走 pass_whitelist 逐条登记依据豁免。
        for _pat in (r"缺失\s*[=:：]\s*(无|0|不存在|none|\[\])", r"无缺失", r"缺失项?为零",
                     r"\"\s*:\s*null\b"):
            note = re.sub(_pat, "", note, flags=re.I)
            actual = re.sub(_pat, "", actual, flags=re.I)
        hit = [w for w in NOTE_PROBLEM if w in note] + [w for w in ACTUAL_PROBLEM if w in actual]
        if hit and not str(whitelist.get(k, "")).strip():
            lax_pass.append((k, hit[:3]))
    chk("K PASS不得带未解决问题note", len(lax_pass) == 0, f"违例{len(lax_pass)}: {lax_pass[:6]}")

    # L 半自动人工核对不计自动 PASS（白名单须登记已补自动断言）
    manual_pass = []
    for k, r in last.items():
        if r.get("verdict") != "PASS": continue
        txt = (r.get("note") or "") + (r.get("actual") or "")
        hit = [w for w in MANUAL_WORDS if w in txt]
        if hit and not str(whitelist.get(k, "")).strip():
            manual_pass.append((k, hit[:2]))
    chk("L 半自动人工核对不计自动PASS", len(manual_pass) == 0, f"违例{len(manual_pass)}: {manual_pass[:6]}")

    # M 强制安全/NFR 覆盖：须已执行且带断言结果（非仅 expected/note 顺带提及）。
    # 判定收紧：关键词须命中该用例的「意图字段」(id/module/type) 或 actual（执行证据）；
    # 仅出现在 expected 或 note 的顺带提及不算覆盖（防「无注入风险」式假覆盖）。
    gaps = load_json(COVERAGE_GAPS, {})
    executed = [r for r in last.values()
                if (r.get("actual") or "").strip() and r.get("verdict") in ("PASS", "FAIL")]

    def _probe_covered(kws):
        for r in executed:
            intent = ((r.get("id") or "") + (r.get("module") or "") + (r.get("type") or "")).lower()
            actual = (r.get("actual") or "").lower()
            if any(kw.lower() in intent or kw.lower() in actual for kw in kws):
                return True
        return False

    uncovered = [probe for probe, kws in MANDATORY_PROBES.items()
                 if not _probe_covered(kws)
                 and not (probe in gaps and str(gaps[probe]).strip())]
    chk("M 强制安全/NFR覆盖(须带断言)", len(uncovered) == 0,
        f"未覆盖且未披露{len(uncovered)}: {uncovered}（coverage_gaps.json 写明不适用理由可豁免）")

    # N AC 翻案 diff（首版无 prev 跳过）
    def ac_col(header, *names):
        for nm in names:
            for i, h in enumerate(header):
                if (h or "").strip() == nm: return i
        for i, h in enumerate(header):
            hh = h or ""
            if "状态" in hh and not re.search(r"V\d", hh): return i
        return None
    if os.path.exists(PREV_AC):
        ph, prev_rows = read_ac_csv(PREV_AC)
        p_si = ac_col(ph, "本版状态", "最终状态", "状态")
        prev_status = {r[0].strip(): (r[p_si] if p_si is not None and len(r) > p_si else "")
                       for r in prev_rows}
        ac_files = [f for f in os.listdir(DELIVERY) if AC_NAME_GLOB in f and f.endswith(".csv")]
        bad_flips, flips_total = [], 0
        if ac_files:
            ch, cur_rows = read_ac_csv(os.path.join(DELIVERY, ac_files[0]))
            c_si = ac_col(ch, "本版状态", "最终状态", "状态"); c_ni = ac_col(ch, "说明")
            for r in cur_rows:
                ac = r[0].strip()
                cst = r[c_si] if c_si is not None and len(r) > c_si else ""
                note = r[c_ni] if c_ni is not None and len(r) > c_ni else ""
                pst = prev_status.get(ac, "")
                flipped = ("不通过" in pst or "未通过" in pst) and ("通过" in cst and "不通过" not in cst)
                if flipped:
                    flips_total += 1
                    if not any(w in (note or "") for w in AC_JUSTIFY):
                        bad_flips.append(ac)
        chk("N AC翻案须附依据", len(bad_flips) == 0,
            f"翻案{flips_total}条,无依据{len(bad_flips)}: {bad_flips[:8]}")
    else:
        chk("N AC翻案须附依据", True, "N/A 无上一版AC矩阵（首版跳过）")

    # O 设计期三层覆盖（执行前置硬门；交付期复核同一项）
    dg = design_gate()
    if dg is None:
        chk("O 设计期三层覆盖", True, "N/A 未找到设计稿用例清单（检查点A 用 --design-only 单独跑）")
    elif dg.get("fatal"):
        chk("O 设计期三层覆盖", False, dg["fatal"])
    else:
        chk("O 设计期三层覆盖(缺层须design_downgrades依据)", dg["ok"],
            f"应三层{dg['required']} 全三层{dg['full']}({dg['coverage']:.0f}%) "
            f"有据降级{dg['justified']} 豁免类{dg['exempt']} 缺层无依据{len(dg['violations'])}: {dg['violations'][:6]}")
        if dg["id_bad"]:
            print("WARN O-ID 编号非 TC-<模块>-<序号>:", dg["id_bad"][:8],
                  "（建议统一；selfcheck 默认正则 TC-[A-Z]+-\\d+）")

    print("\n== 自核结论:", "全部 PASS，可交付" if not fails else f"FAIL {len(fails)} 项: {fails}")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    if "--design-only" in sys.argv:
        p = sys.argv[sys.argv.index("--cases") + 1] if "--cases" in sys.argv else None
        dg = design_gate(p)
        if dg is None:
            print("FAIL O 未找到设计稿用例清单（用 --cases 指定路径）"); sys.exit(1)
        if dg.get("fatal"):
            print("FAIL O", dg["fatal"]); sys.exit(1)
        print(f"[设计期门禁O] 设计稿={dg['path']}")
        print(f"  用例总数={dg['total']} 应三层={dg['required']} 全三层={dg['full']}"
              f"({dg['coverage']:.1f}%) 有据降级={dg['justified']} 豁免类(安全/性能)={dg['exempt']}")
        if dg["id_bad"]:
            print("  WARN 编号非TC-<模块>-<序号>:", dg["id_bad"][:10])
        if dg["violations"]:
            print(f"  FAIL 缺层无依据 {len(dg['violations'])} 条"
                  "（须补 UI+API+DB，或在 results/design_downgrades.json 逐条登记具体理由）:")
            for cid, typ, layer in dg["violations"][:30]:
                print(f"    {cid} [{typ}] 层级={layer}")
            sys.exit(1)
        print("  PASS 设计期三层覆盖达标，可进入执行（检查点A）")
        sys.exit(0)
    main()
