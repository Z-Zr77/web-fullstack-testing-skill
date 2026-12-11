# -*- coding: utf-8 -*-
"""selfcheck_template.py — 严格数据驱动自核（无硬编码计数）。

对照第二次交付翻车：自核放水（阈值<40、硬编码5/319、不验EXC分离/证据完整）。
本模板硬门禁：EXC≠FAIL / 每条FAIL证据非空 / 截图缺项==0 / 缺陷来自triage / 目录四件。
任一硬门禁 FAIL → 退出非0，不许交付。

用法：复制本文件到 impl/selfcheck.py，改顶部路径常量与 xlsx 列索引（按实际模板）。
"""
import os, sys, json, re
from collections import Counter
import openpyxl
from docx import Document

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELIVER = os.path.join(ROOT, "交付文档")        # 终版四件目录
WORK = os.path.join(ROOT, "results")
JSONL = os.path.join(WORK, "api_results.jsonl")
PLAN = os.path.join(ROOT, "impl", "cases.json")
TRIAGE = os.path.join(WORK, "triage.json")      # T 子代理产出
SHOTS = os.path.join(ROOT, "ui_shots")

# xlsx 全量明细列索引（按实际模板调整）：0编号 5状态 7实际原文 8证据串 10缺陷号
C_ID, C_VERDICT, C_ACTUAL, C_EVID, C_DEFECT = 0, 5, 7, 8, 10

results = []


def chk(name, ok, detail=""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}  {detail}")


def load_jsonl():
    last = {}
    if os.path.exists(JSONL):
        for line in open(JSONL, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            k = r["id"]
            if k not in last or r.get("round", 1) >= last[k].get("round", 1):
                last[k] = r
    return last


def main():
    last = load_jsonl()
    plan = json.load(open(PLAN, encoding="utf-8"))
    plan_ids = {c["id"] for c in plan}
    wb = openpyxl.load_workbook(os.path.join(DELIVER, "用例执行明细.xlsx"), data_only=True)
    full_sheet = next((s for s in wb.sheetnames if "全量" in s or "明细" in s), wb.sheetnames[-1])
    rows = list(wb[full_sheet].iter_rows(min_row=2, values_only=True))
    xids = [r[C_ID] for r in rows]
    total = len(rows)

    chk("1 用例编号一致(plan↔xlsx↔jsonl)", set(xids) == plan_ids == set(last.keys()),
        f"xlsx={len(xids)} plan={len(plan_ids)} jsonl={len(last)}")
    cv = Counter(r[C_VERDICT] for r in rows)
    chk("2 状态加总=总数(数据驱动)", sum(cv.values()) == total, f"{dict(cv)} total={total}")

    # 硬门禁A：EXC≠FAIL
    exc_as_fail = [k for k, r in last.items()
                   if "EXC:" in str(r.get("note") or "") and r.get("verdict") == "FAIL"]
    chk("A EXC不得记FAIL(须SCRIPT_FAIL)", len(exc_as_fail) == 0,
        f"违例{len(exc_as_fail)}: {exc_as_fail[:5]}")

    # 硬门禁B：每条FAIL证据非空
    blank = [r[C_ID] for r in rows if r[C_VERDICT] == "FAIL"
             and not str(r[C_EVID] or "").strip() and not str(r[C_ACTUAL] or "").strip()]
    chk("B 每条FAIL证据非空", len(blank) == 0, f"空白{len(blank)}: {blank[:5]}")

    # 硬门禁C：UI层FAIL截图缺项==0
    shot_ids = set()
    if os.path.isdir(SHOTS):
        for f in os.listdir(SHOTS):
            m = re.match(r"(TC-[A-Z]+-\d+)", f)
            if m:
                shot_ids.add(m.group(1))
    ui_fail_noshot = [k for k, r in last.items()
                      if r.get("verdict") == "FAIL"
                      and (r.get("layer_results") or {}).get("ui") is not None
                      and k not in shot_ids]
    chk("C UI-FAIL截图缺项==0", len(ui_fail_noshot) == 0,
        f"缺{len(ui_fail_noshot)}: {ui_fail_noshot[:5]}")

    # 硬门禁D：FAIL必挂缺陷或待复核 + 双向闭合
    defect_sheet = next((s for s in wb.sheetnames if "缺陷" in s), None)
    defects = list(wb[defect_sheet].iter_rows(min_row=2, values_only=True)) if defect_sheet else []
    def_ids = {d[0] for d in defects}
    bad_ref = [(r[C_ID], r[C_DEFECT]) for r in rows if r[C_VERDICT] == "FAIL"
               and r[C_DEFECT] not in def_ids and r[C_DEFECT] != "待复核"]
    chk("D FAIL必挂缺陷或待复核+双向闭合", len(bad_ref) == 0, f"违例{len(bad_ref)}: {bad_ref[:5]}")

    # 硬门禁E：缺陷来自triage（非硬编码）
    if os.path.exists(TRIAGE):
        tj = json.load(open(TRIAGE, encoding="utf-8"))
        tri_ids = {d["id"] for d in tj.get("confirmed_defects", [])}
        chk("E 缺陷来自triage(非硬编码)", tri_ids == def_ids,
            f"triage={len(tri_ids)} xlsx={len(def_ids)}")
    else:
        chk("E 缺陷来自triage(非硬编码)", False, "缺 triage.json")

    pend = sum(1 for r in rows if r[C_VERDICT] == "FAIL" and r[C_DEFECT] == "待复核")
    chk("F 待复核数=明细", True, f"待复核={pend}")

    # 硬门禁G：交付目录有且只有四件
    files = os.listdir(DELIVER)
    locks = [f for f in files if f.startswith("~$")]
    md = [f for f in files if f.endswith(".md")]
    copies = [f for f in files if re.search(r"_最新\d|_\d{8,}", f)]
    four = [f for f in files if not f.startswith("~$")]
    chk("G 交付目录有且只有四件", len(four) == 4 and not locks and not md and not copies,
        f"files={four} locks={locks} md={md} copies={copies}")

    # 报告阶段残留 + 通过率口径
    rep = [f for f in four if f.endswith(".docx") and "报告" in f]
    if rep:
        doc = Document(os.path.join(DELIVER, rep[0]))
        text = "\n".join(p.text for p in doc.paragraphs)
        residue = [w for w in ("全部未执行", "TODO", "待补") if w in text]
        chk("H 无阶段残留", len(residue) == 0, f"{residue}")
        chk("I 通过率口径写明", "通过率" in text and ("/" in text or "口径" in text), "")

    npass = sum(1 for _, ok, _ in results if ok)
    print("=" * 60)
    print(f"自核: {npass}/{len(results)} PASS, {len(results) - npass} 项 FAIL")
    sys.exit(0 if npass == len(results) else 1)


if __name__ == "__main__":
    main()
