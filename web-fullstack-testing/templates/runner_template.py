# -*- coding: utf-8 -*-
"""runner_template.py — 三层执行 runner 参考实现。

关键修复（对照第二次交付翻车）：
  * 异常 → SCRIPT_FAIL（绝不 FAIL）——脚本失败 ≠ 产品缺陷（红线2）
  * note 字段必写（EXC原因 / BLOCKED原因），make_final 须把它落进 xlsx
  * --only / --redo 断点续跑；JSONL 即时追加；round 递增取最大
  * 截图纪律（对照 V1.4 翻车）：每用例唯一命名 <cid>-<step>.png；截前验非404/错误页；
    截后验非空白(size≥MIN_SHOT_BYTES)；全局哈希登记防跨用例复用；复用/404/空白 → 降级 OBS
  * PASS 纪律：note/actual 含未解决问题词、或靠人工核对的半自动用例 → 自动降级 OBS（红线）

用法：复制本文件到 impl/runner.py，填 HANDLERS / 造数 lib / PLAN 路径。
状态机：PASS / FAIL / OBS / BLOCKED / SCRIPT_FAIL
  （待复核 PENDING 由 triage 阶段对「FAIL 且无缺陷」者赋予，runner 不直接产）
"""
import json, os, time, argparse, traceback, hashlib
from datetime import datetime, timezone
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 工作根
RESULTS = os.path.join(ROOT, "results")
JSONL = os.path.join(RESULTS, "api_results.jsonl")
PLAN = os.path.join(ROOT, "impl", "cases.json")   # 用例全集 [{id,module,priority,expected,...}]
SHOTS = os.path.join(ROOT, "ui_shots")            # 截图目录（每用例唯一命名）
SHOTS_JSON = os.path.join(RESULTS, "shots.json")  # 截图审计台账 {cid:[{file,sha256,bytes,url,title,reused}]}

# ---- 截图纪律常量 ----
MIN_SHOT_BYTES = 2000          # 小于此值视为空白/渲染失败截图
KNOWN_BAD_SHOT_HASHES = set()  # 已知404/错误页截图的 sha256（首跑后把错误页哈希填进来）
# PASS 不得携带的「未解决问题」词（命中→降级 OBS，红线）
NOTE_PROBLEM = ("null", "缺失", "未校验", "未取到", "不生效", "未生效", "待复核",
                "仍有", "仍为", "恒为", "恒定", "数据丢失")
ACTUAL_PROBLEM = ("==null", "为null", "null）", "null(", "缺失", "未校验", "未取到",
                  "不生效", "未生效", "数据丢失", "越权成功", "注入成功")
MANUAL_WORDS = ("人工核对", "人工复核", "半自动", "见截图人工", "以人工", "手动核对",
                "人工确认", "人工验证", "目视", "肉眼", "看图")
EXECUTOR = "impl/runner.py"   # 落盘 executor 标识（按本系统改）
_SHOT_REGISTRY = {}            # sha256 -> 首次使用它的 cid（防跨用例复用）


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

# ---- 截图纪律：唯一命名 + 非404 + 非空白 + 防复用 ----
_SHOT_AUDIT = {}   # cid -> [shot metadata]


def _page_is_error(page):
    """截前判断当前页是否 404/错误页（按 URL/标题启发式；项目可替换为响应码判断）。"""
    try:
        url = (page.url or "").lower()
        title = (page.title() or "").lower()
    except Exception:
        return False
    bad = ("404", "not found", "not-found", "error", "500", "页面不存在", "找不到")
    return any(b in url or b in title for b in bad)


def capture_shot(page, cid, step="main"):
    """对当前页截图，唯一命名 <cid>-<step>.png，并做空白/404/复用检测。
    返回 evidence 文件名(str)；审计元数据写入 _SHOT_AUDIT，供 selfcheck 门禁J 复核。
    flags 非空时 guard_verdict 会把 PASS 降级 OBS。"""
    os.makedirs(SHOTS, exist_ok=True)
    fname = f"{cid}-{step}.png"
    path = os.path.join(SHOTS, fname)
    flags = []
    if _page_is_error(page):
        flags.append("404/error页")
    try:
        page.screenshot(path=path, full_page=True)
    except Exception as e:
        flags.append(f"截图异常:{type(e).__name__}")
    sha, size = "", 0
    if os.path.exists(path):
        data = open(path, "rb").read()
        size = len(data)
        sha = hashlib.sha256(data).hexdigest()
        if size < MIN_SHOT_BYTES:
            flags.append("空白/过小")
        if sha in KNOWN_BAD_SHOT_HASHES:
            flags.append("已知错误页哈希")
        prev = _SHOT_REGISTRY.get(sha)
        if prev and prev != cid:
            flags.append(f"复用自{prev}")
        elif not prev:
            _SHOT_REGISTRY[sha] = cid
    meta = {"file": fname, "sha256": sha, "bytes": size, "flags": flags}
    try:
        meta["url"] = page.url
    except Exception:
        pass
    _SHOT_AUDIT.setdefault(cid, []).append(meta)
    return fname


def guard_verdict(out, cid):
    """PASS 纪律闸门：note/actual 含未解决问题词、靠人工核对、或截图复用/404/空白
    → 自动降级 OBS（绝不把「带病 PASS」写进结果）。返回修正后的 out。"""
    v = out.get("verdict")
    if v != "PASS":
        return out
    note = str(out.get("note", "") or "")
    actual = str(out.get("actual", "") or "")
    blob = note + " " + actual
    reasons = []
    if any(w in note for w in NOTE_PROBLEM) or any(w in actual for w in ACTUAL_PROBLEM):
        reasons.append("note/actual含未解决问题")
    if any(w in blob for w in MANUAL_WORDS):
        reasons.append("半自动人工核对不计自动PASS")
    for meta in _SHOT_AUDIT.get(cid, []):
        if meta.get("flags"):
            reasons.append("截图问题:" + ",".join(meta["flags"]))
            break
    if reasons:
        out["verdict"] = "OBS"
        out["note"] = (note + " | 自动降级OBS: " + "; ".join(reasons)).strip(" |")
    return out


def flush_shots():
    os.makedirs(RESULTS, exist_ok=True)
    with open(SHOTS_JSON, "w", encoding="utf-8") as f:
        json.dump(_SHOT_AUDIT, f, ensure_ascii=False, indent=1)


# ---- HANDLERS：每用例一个函数，返回 dict(verdict, actual, evidence, note, defectId) ----
# verdict 只能是 PASS/FAIL/OBS/BLOCKED；异常由 runner 兜底成 SCRIPT_FAIL。
# 例（示例 handler，模块/用例号取自某教学系统仅作示例；截图用 capture_shot 唯一命名，勿手拼共享文件名）：
# def h_TC_SUBJ_010(case):
#     api = ...; ui = ...; db = ...
#     shot = capture_shot(page, "TC-SUBJ-010", "list")   # -> TC-SUBJ-010-list.png
#     if api_ok and ui_ok and db_ok:
#         return {"verdict": "PASS", "actual": "三层一致", "evidence": [shot]}
#     return {"verdict": "FAIL", "actual": "期望X实际Y", "evidence": [capture_shot(page,"TC-SUBJ-010","fail")]}
# 半自动（靠人工看截图）用例：verdict 给 OBS，note 写"人工核对:..."，不要给 PASS。
HANDLERS = {
    # "TC-SUBJ-010": h_TC_SUBJ_010,
}


def run_case(case, rnd):
    cid = case["id"]
    base = {"id": cid, "round": rnd, "module": case.get("module"),
            "priority": case.get("priority"), "expected": case.get("expected"),
            "executedAt": now(), "executor": EXECUTOR}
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
        rec = {**base, "verdict": v, "actual": out.get("actual", ""),
               "evidence": out.get("evidence", []), "note": out.get("note", ""),
               "defectId": out.get("defectId")}
        return guard_verdict(rec, cid)   # PASS 纪律：带病 PASS 自动降级 OBS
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
    flush_shots()   # 截图审计台账落盘，供 selfcheck 门禁J 复核
    print("汇总:", dict(Counter(r["verdict"] for r in last.values())))


if __name__ == "__main__":
    main()
