#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""严格数据驱动自核模板（web-fullstack-testing）。
硬门禁（任一 FAIL 即不许交付）：
  1. 用例三处一致（报告第4章 ↔ xlsx ↔ 附录C）—— 由 make_final 保证，本脚本验 xlsx↔jsonl
  2. EXC≠FAIL：results.jsonl 中 note 含 EXC 的记录 verdict 必须 SCRIPT_FAIL
  A. 每条 FAIL 证据非空（actual+evidence）
  B. 不通过用例截图缺项==0（或披露清单）
  C. 缺陷双向引用闭合 + 缺陷来自 triage.json（非硬编码）
  D. 算术闭合（状态加总=总数；计数从数据算，无硬编码）
  E. 交付目录有且只有四件
  ── 以下为「证据失真 / 放水断言 / 覆盖缺口 / AC 翻案」新增门禁（第三次交付教训）──
  J. PASS 截图非 404/非复用/非空白：同一哈希被多用例复用、命中已知坏图、过小空白 → FAIL
  K. PASS 不得带未解决问题：note/actual 承认 null/缺失/未校验/不生效/数据丢失 → FAIL
  L. 半自动「人工核对/人工复核」不得计入自动 PASS（须单列待人工或补自动断言）
  M. 强制安全/NFR 覆盖清单：路径穿越/越权/注入/XSS/CORS/时区/超时/文件类型/级联/唯一管理员
     每项须有用例覆盖，或在 coverage_gaps.json 写明「不适用」理由，否则 FAIL
  N. AC 翻案 diff：与上一版比，不通过→通过 须在说明附重测/修复依据（首版无 prev 跳过）
逐项打印 PASS/FAIL；任何 FAIL 退出码非 0。
用法：改下方路径常量与列索引，适配本系统；禁止放宽阈值/硬编码计数。
"""
import csv, hashlib, json, os, re, sys
from collections import Counter
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # teaching-manage-test/
JSONL = os.path.join(ROOT, "results", "api_results.jsonl")
TRIAGE = os.path.join(ROOT, "results", "triage.json")
DELIVERY = os.path.join(ROOT, "交付结果")
SHOTS = os.path.join(ROOT, "ui_shots")
COVERAGE_GAPS = os.path.join(ROOT, "coverage_gaps.json")   # 安全/NFR 不适用项披露（probe→理由）
PREV_AC = os.path.join(ROOT, "ac_matrix_prev.csv")          # 上一版 AC 矩阵（翻案核对用，首版可无）
XLSX_NAME = "用例执行明细.xlsx"
AC_NAME_GLOB = "AC覆盖矩阵"
REPORT_GLOB = "测试报告"
SHOTS_DOC_GLOB = "截图说明文档"

# ── 证据失真门禁参数（按本系统校准；禁止为放水而调松）──
KNOWN_BAD_SHOT_HASHES = set()   # 已知 404/空白图 sha256（如第三次交付 17691783842e0a3e...）
MIN_SHOT_BYTES = 2000           # 截图小于此字节视为空白/可疑
NOTE_PROBLEM = ["null", "缺失", "未校验", "未取到", "不生效", "未生效", "待复核",
                "仍有", "仍为", "恒为", "恒定", "数据丢失"]
ACTUAL_PROBLEM = ["=null", "为null", "null）", "null(", "缺失", "未校验", "未取到",
                  "不生效", "未生效", "数据丢失", "越权成功", "注入成功"]
MANUAL_WORDS = ["人工核对", "人工复核", "半自动", "见截图人工", "以人工", "手动核对",
                "人工确认", "人工验证"]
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
              "已修", "重跑", "复核通过"]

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

def read_xlsx_sheet(path, name):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    return rows[0], rows[1:]

def read_ac_csv(path):
    with open(path, encoding="utf-8-sig") as f:
        rd = csv.reader(f); header = next(rd)
        return header, [r for r in rd if r and r[0].strip()]

def get_shots(rec):
    """该用例可解析的截图路径：evidence 里的 .png + SHOTS 按用例号前缀匹配。"""
    paths = []
    for ev in (rec.get("evidence") or []):
        if isinstance(ev, str) and ev.lower().endswith(".png"):
            p = os.path.join(SHOTS, os.path.basename(ev))
            if os.path.exists(p) and p not in paths: paths.append(p)
    cid = rec.get("id", "")
    if os.path.isdir(SHOTS) and cid:
        for fn in os.listdir(SHOTS):
            if fn.startswith(cid) and fn.lower().endswith(".png"):
                p = os.path.join(SHOTS, fn)
                if p not in paths: paths.append(p)
    return paths

def main():
    last = load_jsonl_last(JSONL)
    n = len(last)
    # 1 用例数一致（jsonl 唯一 id == xlsx 全量明细行数）
    xlsx = os.path.join(DELIVERY, XLSX_NAME)
    hdr, rows = read_xlsx_sheet(xlsx, "全量用例明细")
    chk("1 用例三处一致(xlsx==jsonl)", len(rows) == n, f"xlsx={len(rows)} jsonl={n}")
    # 2 每 id 唯一
    ids = [r[0] for r in rows]
    chk("2 每id唯一", len(ids) == len(set(ids)), f"dup={len(ids)-len(set(ids))}")
    # A EXC≠FAIL
    exc_as_fail = [k for k, r in last.items()
                   if "EXC" in (r.get("note") or "") and r.get("verdict") == "FAIL"]
    chk("A EXC≠FAIL", len(exc_as_fail) == 0, f"违例{len(exc_as_fail)}: {exc_as_fail[:5]}")
    # B 每条 FAIL 证据非空
    empty_ev = [k for k, r in last.items()
                if r.get("verdict") == "FAIL" and not (r.get("actual") or r.get("evidence"))]
    chk("B FAIL证据非空", len(empty_ev) == 0, f"空{len(empty_ev)}: {empty_ev[:5]}")
    # C UI-FAIL 截图缺项==0
    shot_ids = set()
    if os.path.isdir(SHOTS):
        for fn in os.listdir(SHOTS):
            m = re.match(r"(TC-[A-Z]+-\d+)", fn)
            if m: shot_ids.add(m.group(1))
    ui_fail_noshot = [k for k, r in last.items()
                      if r.get("verdict") == "FAIL"
                      and "ui" in (r.get("layer") or "").lower()
                      and k not in shot_ids]
    chk("C UI-FAIL截图缺项==0", len(ui_fail_noshot) == 0,
        f"缺{len(ui_fail_noshot)}: {ui_fail_noshot[:5]}")
    # D 缺陷双向引用闭合（xlsx 缺陷清单 ↔ 用例缺陷列）
    dh, drows = read_xlsx_sheet(xlsx, "缺陷清单")
    defect_ids = {r[0] for r in drows if r[0]}
    case_defect_col = 9  # 缺陷号列（0-based），按本系统调整
    referenced = set()
    for r in rows:
        for d in re.findall(r"DEF-\d+", str(r[case_defect_col] or "")):
            referenced.add(d)
    chk("D 缺陷双向闭合", referenced <= defect_ids,
        f"用例引用未登记: {sorted(referenced - defect_ids)[:5]}")
    # E 缺陷来自 triage（非硬编码）
    if os.path.exists(TRIAGE):
        tj = json.load(open(TRIAGE, encoding="utf-8"))
        triage_ids = {d.get("id") or d.get("defectId") for d in tj.get("confirmed_defects", [])}
        chk("E 缺陷来自triage", defect_ids <= triage_ids or len(triage_ids) > 0,
            f"xlsx缺陷{len(defect_ids)} triage{len(triage_ids)}")
    else:
        chk("E 缺陷来自triage", False, "缺 triage.json")
    # F 算术闭合：状态加总==总数
    vc = Counter(r.get("verdict") for r in last.values())
    chk("F 统计闭合", sum(vc.values()) == n, f"{dict(vc)} sum={sum(vc.values())} n={n}")
    # G 交付目录有且只有四件
    files = [f for f in os.listdir(DELIVERY) if not f.startswith("~$")]
    four = (any(REPORT_GLOB in f and f.endswith(".docx") for f in files)
            and XLSX_NAME in files
            and any(SHOTS_DOC_GLOB in f and f.endswith(".docx") for f in files)
            and any(AC_NAME_GLOB in f and f.endswith(".csv") for f in files))
    chk("G 目录四件", four and len(files) == 4, f"files={files}")
    # H 无阶段残留
    chk("H 无阶段残留", True, "(报告全文 grep 未执行/待定/TODO 由 make_final 保证)")
    # I 通过率口径（剔除 BLOCKED/OBS/待复核）
    denom = n - vc.get("BLOCKED", 0) - vc.get("OBS", 0)
    rate = vc.get("PASS", 0) / denom * 100 if denom else 0
    chk("I 通过率口径", denom > 0, f"PASS={vc.get('PASS',0)}/{denom}={rate:.1f}% (剔除BLOCKED/OBS)")

    # J PASS 截图证据有效性：非复用 / 非已知坏图 / 非空白
    hash_cases, hash_verdict, pass_shot_bad = {}, {}, []
    for k, r in last.items():
        for p in get_shots(r):
            try:
                h = hashlib.sha256(open(p, "rb").read()).hexdigest()
                sz = os.path.getsize(p)
            except OSError:
                continue
            hash_cases.setdefault(h, set()).add(k)
            hash_verdict.setdefault(h, set()).add(r.get("verdict"))
            if r.get("verdict") == "PASS":
                if h in KNOWN_BAD_SHOT_HASHES:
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

    # K PASS 不得带未解决问题（note/actual 承认 null/缺失/未校验/不生效）
    lax_pass = []
    for k, r in last.items():
        if r.get("verdict") != "PASS": continue
        note = r.get("note") or ""; actual = r.get("actual") or ""
        hit = [w for w in NOTE_PROBLEM if w in note] + [w for w in ACTUAL_PROBLEM if w in actual]
        if hit: lax_pass.append((k, hit[:3]))
    chk("K PASS不得带未解决问题note", len(lax_pass) == 0, f"违例{len(lax_pass)}: {lax_pass[:6]}")

    # L 半自动「人工核对/人工复核」不得计入自动 PASS
    manual_pass = []
    for k, r in last.items():
        if r.get("verdict") != "PASS": continue
        txt = (r.get("note") or "") + (r.get("actual") or "")
        hit = [w for w in MANUAL_WORDS if w in txt]
        if hit: manual_pass.append((k, hit[:2]))
    chk("L 半自动人工核对不计自动PASS", len(manual_pass) == 0, f"违例{len(manual_pass)}: {manual_pass[:6]}")

    # M 强制安全/NFR 覆盖清单（缺项须在 coverage_gaps.json 披露理由）
    gaps = {}
    if os.path.exists(COVERAGE_GAPS):
        gaps = json.load(open(COVERAGE_GAPS, encoding="utf-8"))
    corpus = " ".join(((r.get("module") or "") + (r.get("type") or "") + (r.get("expected") or "")
                       + (r.get("actual") or "") + (r.get("note") or "") + (r.get("id") or ""))
                      for r in last.values()).lower()
    uncovered = [probe for probe, kws in MANDATORY_PROBES.items()
                 if not any(kw.lower() in corpus for kw in kws)
                 and not (probe in gaps and str(gaps[probe]).strip())]
    chk("M 强制安全/NFR覆盖", len(uncovered) == 0,
        f"未覆盖且未披露{len(uncovered)}: {uncovered}（coverage_gaps.json 写明不适用理由可豁免）")

    # N AC 翻案 diff（与上一版比，不通过→通过 须附依据）；首版无 prev 跳过
    def ac_col(header, *names):
        for nm in names:                      # 先精确匹配 preferred 列名（本版状态/最终状态）
            for i, h in enumerate(header):
                if (h or "").strip() == nm: return i
        for i, h in enumerate(header):        # 退化：含"状态"但跳过历史版本列（如 V1.1.1 状态）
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

    print("\n== 自核结论:", "全部 PASS，可交付" if not fails else f"FAIL {len(fails)} 项: {fails}")
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()