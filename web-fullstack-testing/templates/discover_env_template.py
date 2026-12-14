# -*- coding: utf-8 -*-
"""discover_env_template.py — 解释器 + 浏览器一致性发现，写 results/env.json（本机台账）。

为什么需要：agent 默认可能用自带 bundled Python（只有 openpyxl/docx），而用户 pip 装到
系统 Python；二者包不互通 → 新会话 env_check 报 MISSING「扫不出」。本脚本**在运行时发现**
本机真正齐备的解释器与可复用浏览器，把发现值（绝对路径/版本）写进 results/env.json（gitignore
的本机台账），**技能文件里不写死任何机器路径、不 setx**。新会话先读台账复用，失效再重新发现。

用法：python discover_env_template.py [--workdir 工作根]
输出：results/env.json {python_executable, playwright_version, playwright_browsers_path,
      chromium_rev_discovered, chromium_rev_expected, browser_action, missing, discovered_at}
"""
import os
import sys
import json
import shutil
import subprocess
import glob
import argparse
import datetime

REQUIRED_MODS = ["playwright", "requests", "pymysql"]


def interpreter_candidates():
    c = [os.environ.get("TEST_PYTHON"), shutil.which("python"), shutil.which("python3")]
    for v in (".venv", "venv"):
        c.append(os.path.join(v, "Scripts", "python.exe"))
        c.append(os.path.join(v, "bin", "python"))
    c.append(sys.executable)  # 当前解释器（可能是 bundled）兜底
    seen, out = set(), []
    for x in c:
        if x and os.path.exists(x) and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def has_mods(exe, mods):
    try:
        r = subprocess.run(
            [exe, "-c", "import importlib.util as u;print(all(u.find_spec(m) for m in %r))" % (mods,)],
            capture_output=True, text=True, timeout=60)
        return r.stdout.strip().endswith("True")
    except Exception:
        return False


def mod_version(exe, mod):
    code = ("import importlib.metadata as md\n"
            "try:\n    print(md.version(%r))\n"
            "except Exception:\n"
            "    import %s as m;print(getattr(m,'__version__',''))" % (mod, mod))
    try:
        r = subprocess.run([exe, "-c", code], capture_output=True, text=True, timeout=60)
        return r.stdout.strip()
    except Exception:
        return ""


def expected_chromium_rev(exe):
    code = ("import playwright,os,json;"
            "p=os.path.join(os.path.dirname(playwright.__file__),'driver','package','browsers.json');"
            "d=json.load(open(p,encoding='utf-8'));"
            "print(next(b['revision'] for b in d['browsers'] if b['name']=='chromium'))")
    try:
        r = subprocess.run([exe, "-c", code], capture_output=True, text=True, timeout=60)
        return r.stdout.strip()
    except Exception:
        return ""


def browser_dir_candidates(workdir):
    c = [os.environ.get("PLAYWRIGHT_BROWSERS_PATH")]
    la = os.environ.get("LOCALAPPDATA")
    if la:
        c.append(os.path.join(la, "ms-playwright"))
    c.append(os.path.join(workdir, "pw", "browsers"))
    c.append(os.path.join(workdir, "browsers"))
    p = workdir
    for _ in range(3):  # 向上 3 级补盲（别的会话装在别处）
        p = os.path.dirname(p)
        c.append(os.path.join(p, "pw", "browsers"))
        c.append(os.path.join(p, "browsers"))
    seen, out = set(), []
    for x in c:
        if x and os.path.isdir(x) and x not in seen:
            seen.add(x)
            out.append(x)
    return out


def discover_chromium(dirs):
    for d in dirs:
        revs = sorted({os.path.basename(g).split("-", 1)[1]
                       for g in glob.glob(os.path.join(d, "chromium-*"))
                       if os.path.isdir(g) and "-" in os.path.basename(g)})
        if revs:
            return d, revs[-1]
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=".")
    a = ap.parse_args()
    workdir = os.path.abspath(a.workdir)
    os.makedirs(os.path.join(workdir, "results"), exist_ok=True)

    cands = interpreter_candidates()
    exe = next((c for c in cands if has_mods(c, REQUIRED_MODS)), None)
    missing = []
    if exe is None:  # 退而求其次：有 playwright 的（UI 必需），其余记 missing
        exe = next((c for c in cands if has_mods(c, ["playwright"])), None)
        if exe:
            missing = [m for m in REQUIRED_MODS if not has_mods(exe, [m])]
    pw_ver = mod_version(exe, "playwright") if exe else ""
    exp_rev = expected_chromium_rev(exe) if exe else ""

    bdir, disc_rev = discover_chromium(browser_dir_candidates(workdir))
    if bdir and exp_rev and disc_rev == exp_rev:
        action = "reuse"
    elif bdir and exp_rev and disc_rev != exp_rev:
        action = "pin-or-download"  # 经同意 pin playwright 到匹配 disc_rev 的版本，或下载 exp_rev
    elif not bdir:
        action = "install"  # 经同意装隔离目录
    else:
        action = "unknown"

    env = {
        "python_executable": exe,
        "playwright_version": pw_ver,
        "playwright_browsers_path": bdir,
        "chromium_rev_discovered": disc_rev,
        "chromium_rev_expected": exp_rev,
        "browser_action": action,
        "missing": missing,
        "interpreter_candidates_probed": cands,
        "discovered_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    out = os.path.join(workdir, "results", "env.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(env, f, ensure_ascii=False, indent=2)
    print("解释器:", exe or "NONE(齐备者未找到)")
    print("playwright:", pw_ver or "-", "期望chromium rev:", exp_rev or "-")
    print("浏览器目录:", bdir or "-", "发现rev:", disc_rev or "-", "动作:", action)
    print("missing:", missing or "none")
    print("台账:", out)
    return 0 if exe else 1


if __name__ == "__main__":
    sys.stdout = open(sys.stdout.fileno(), mode="w", encoding="utf-8", buffering=1)
    sys.exit(main())