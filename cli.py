"""miru3D command line: print marks for an AI, and fill the two side panels.

Marks (what you clicked in the viewer):
  python cli.py marks [--last N] [--version TEXT]    print marks as JSON lines (image paths made absolute)

"Please look here" panel (an AI asks you to look at a spot; clicking jumps there):
  python cli.py look-add "<version text>" "<what to look at>" [--az DEG] [--el DEG] [--blink 0..1]
                         [--size-cm CM] [--compare "<version text>"] [--focus "<object name text>"]
  python cli.py look-done <id|all>

"Running tasks" panel (whoever is working writes what they are doing):
  python cli.py task-start "<who>" "<what>" ["<goal>"]       -> prints an id
  python cli.py task-update <id> "<doing now>"
  python cli.py task-end <id> "<result>"

"<version text>" is matched as a substring of the .blend file name of an exported version.
"""
import argparse
import json
import os
import sys
import time
import uuid

ROOT = os.path.dirname(os.path.abspath(__file__))


def data_dir():
    for name in ("config.json", "config.example.json"):
        fp = os.path.join(ROOT, name)
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as f:
                d = json.load(f).get("data_dir", "data")
            d = os.path.expanduser(d)
            return d if os.path.isabs(d) else os.path.normpath(os.path.join(ROOT, d))
    return os.path.join(ROOT, "data")


DATA = data_dir()
TASKS = os.path.join(DATA, "tasks.json")
LOOK = os.path.join(DATA, "look.json")
MARKS = os.path.join(DATA, "marks.jsonl")
KEEP_TASKS = 30


def read(fp, default):
    try:
        with open(fp, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write(fp, obj):
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(fp + ".tmp", fp)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("marks")
    m.add_argument("--last", type=int, default=0)
    m.add_argument("--version", default="")
    la = sub.add_parser("look-add")
    la.add_argument("version")
    la.add_argument("what")
    la.add_argument("--az", type=float)
    la.add_argument("--el", type=float)
    la.add_argument("--blink", type=float)
    la.add_argument("--size-cm", type=float, dest="cm")
    la.add_argument("--compare", default="")
    la.add_argument("--focus", default="")
    ld = sub.add_parser("look-done")
    ld.add_argument("id")
    ts = sub.add_parser("task-start")
    ts.add_argument("who")
    ts.add_argument("what")
    ts.add_argument("goal", nargs="?", default="")
    tu = sub.add_parser("task-update")
    tu.add_argument("id")
    tu.add_argument("now")
    te = sub.add_parser("task-end")
    te.add_argument("id")
    te.add_argument("result")
    a = ap.parse_args()
    now = time.time()

    if a.cmd == "marks":
        rows = []
        if os.path.exists(MARKS):
            with open(MARKS, encoding="utf-8") as f:
                rows = [json.loads(x) for x in f if x.strip()]
        if a.version:
            rows = [r for r in rows if a.version in (r.get("version_name") or "") or a.version in (r.get("version") or "")]
        if a.last:
            rows = rows[-a.last:]
        for r in rows:
            r.pop("point_gl", None)
            if r.get("image"):
                r["image"] = os.path.normpath(os.path.join(DATA, r["image"]))
            print(json.dumps(r, ensure_ascii=False))
        return 0

    if a.cmd == "look-add":
        rows = read(LOOK, [])
        r = {"id": uuid.uuid4().hex[:6], "version": a.version, "what": a.what, "az": a.az, "el": a.el,
             "blink": a.blink, "cm": a.cm, "compare": a.compare, "focus": a.focus, "t": now}
        rows.append(r)
        write(LOOK, rows)
        print(r["id"])
        return 0
    if a.cmd == "look-done":
        rows = read(LOOK, [])
        write(LOOK, [] if a.id == "all" else [x for x in rows if x["id"] != a.id])
        return 0

    rows = read(TASKS, [])
    if a.cmd == "task-start":
        r = {"id": uuid.uuid4().hex[:6], "who": a.who, "what": a.what, "goal": a.goal,
             "start": now, "now": "", "now_t": now, "end": None, "result": ""}
        rows.append(r)
        write(TASKS, rows[-KEEP_TASKS:])
        print(r["id"])
        return 0
    r = next((x for x in rows if x["id"] == a.id), None)
    if r is None:
        print("no task with that id", file=sys.stderr)
        return 1
    if a.cmd == "task-update":
        r["now"], r["now_t"] = a.now, now
    else:
        r["result"], r["end"], r["now_t"] = a.result, now, now
    write(TASKS, rows[-KEEP_TASKS:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
