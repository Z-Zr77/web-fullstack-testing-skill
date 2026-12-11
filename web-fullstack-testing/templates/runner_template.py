# -*- coding: utf-8 -*-
"""runner_template.py — 三层执行 runner 参考实现。

关键修复（对照第二次交付翻车）：
  * 异常 → SCRIPT_FAIL（绝不 FAIL）——脚本失败 ≠ 产品缺陷（红线2）
  * note 字段必写（EXC原因 / BLOCKED原因），make_final 须把它落进 xlsx
  * --only / --redo 断点续跑；JSONL 即时追加；round 递增取最大

用法：复制本文件到 impl/runner.py，填 HANDLERS / 造数 lib / PLAN 路径。
状态机：PASS / FAIL / OBS / BLOCKED / SCRIPT_FAIL
  （待复核 PENDING 由 triage 阶段对「FAIL 且无缺陷」者赋予，runner 不直接产）
"""
import json, os, time, argparse, traceback
from datetime import datetime, timezone
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 工作根
RESULTS = os.path.join(ROOT, "results")
JSONL = os.path.join(RESULTS, "api_results.jsonl")
PLAN = os.path.join(ROOT, "impl", "cases.json")   # 用例全集 [{id,module,priority,expected,...}]


def now():
    return datetime.now(timezone.utc).isoformat()


def load_plan():
    with open(PLAN, encoding="utf-8") as f:
        return json.load(f)


def done_ids():
    """每个 id 取最大 round 的最后一行 = 已完成。"""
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


def next_round(last, cid):
    return last.get(cid, {}).get("round", 0) + 1


def record(rec):
    os.makedirs(RESULTS, exist_ok=True)
    with open(JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


class Gate:
    """限流闸门（令牌桶，简化）。压测前先探容量再定 cap。"""
    def __init__(self, cap_per_min=80):
        self.cap = cap_per_min
        self.tokens = float(cap_per_min)
        self.t = time.time()

    def wait(self):
        while True:
            nowt = time.time()
            self.tokens = min(self.cap, self.tokens + (nowt - self.t) * self.cap / 60.0)
            self.t = nowt
            if self.tokens >= 1:
                self.tokens -= 1
                return
            time.sleep(0.2)


GATE = Gate()

# ---- HANDLERS：每用例一个函数，返回 dict(verdict, actual, evidence, note, defectId) ----
# verdict 只能是 PASS/FAIL/OBS/BLOCKED；异常由 runner 兜底成 SCRIPT_FAIL。
# 例：
# def h_TC_SUBJ_010(case):
#     api = ...; ui = ...; db = ...
#     if api_ok and ui_ok and db_ok:
#         return {"verdict": "PASS", "actual": "三层一致", "evidence": ["TC-SUBJ-010.png"]}
#     return {"verdict": "FAIL", "actual": "期望X实际Y", "evidence": ["TC-SUBJ-010-fail.png"]}
HANDLERS = {
    # "TC-SUBJ-010": h_TC_SUBJ_010,
}


def run_case(case, rnd):
    cid = case["id"]
    base = {"id": cid, "round": rnd, "module": case.get("module"),
            "priority": case.get("priority"), "expected": case.get("expected"),
            "executedAt": now(), "executor": "impl/runner.py"}
    h = HANDLERS.get(cid)
    if h is None:
        return {**base, "verdict": "BLOCKED", "actual": "", "evidence": [],
                "note": "无handler，待写码", "defectId": None}
    GATE.wait()
    try:
        out = h(case) or {}
        v = out.get("verdict", "FAIL")
        if v not in ("PASS", "FAIL", "OBS", "BLOCKED"):
            raise ValueError(f"非法verdict {v}")
        return {**base, "verdict": v, "actual": out.get("actual", ""),
                "evidence": out.get("evidence", []), "note": out.get("note", ""),
                "defectId": out.get("defectId")}
    except Exception as e:
        # 关键：脚本/环境异常 → SCRIPT_FAIL，绝不 FAIL（红线2）
        return {**base, "verdict": "SCRIPT_FAIL", "actual": "", "evidence": [],
                "note": f"EXC: {type(e).__name__}: {str(e)[:300]}",
                "defectId": None, "trace": traceback.format_exc()[-800:]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="逗号分隔，只跑这些id")
    ap.add_argument("--redo", action="store_true", help="已完成也重跑新round")
    args = ap.parse_args()
    plan = load_plan()
    last = done_ids()
    only = set(args.only.split(",")) if args.only else None
    todo = []
    for c in plan:
        cid = c["id"]
        if only and cid not in only:
            continue
        if not args.redo and cid in last:
            continue  # 续跑：跳过已完成
        todo.append(c)
    print(f"待跑 {len(todo)}/{len(plan)}（已完成 {len(last)}）")
    for i, c in enumerate(todo, 1):
        rec = run_case(c, next_round(last, c["id"]))
        record(rec)
        last[c["id"]] = rec
        print(f"[{i}/{len(todo)}] {c['id']} -> {rec['verdict']}")
    print("汇总:", dict(Counter(r["verdict"] for r in last.values())))


if __name__ == "__main__":
    main()
