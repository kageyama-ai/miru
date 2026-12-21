# miru3D "AI check" (optional): the viewer renders the model from a few angles,
# this module asks Gemini Decision 2 yes/no questions about each picture, and keeps
# only the pictures where something looks broken. Standard library only (urllib).
#
# Nothing here runs unless the API key environment variable is set and "ai.enabled"
# is not false in the config. The key is read from the environment on each run and
# is never written to disk, logged, or sent to the browser.
import base64, datetime, json, os, threading, time, urllib.error, urllib.request

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"

DEFAULTS = {
    "enabled": True,
    "key_env": "GEMINI_API_KEY",
    "model": "gemini-decision-2",
    "auto": False,
    "max_calls_per_check": 8,
    "max_calls_per_day": 40,
    "threshold": 0.6,
    "image_size": 768,
    "timeout_sec": 60,
    "context": "",
    "questions": [],
}

# Questions that apply to any character. Each one is a yes/no question; "yes" means
# "something looks broken here". "tags" (optional) limits a question to some views.
DEFAULT_QUESTIONS = [
    {"key": "hole", "ja": "穴・破れ", "en": "Hole / tear",
     "q": "Is there a hole, tear, crack or missing patch in the model's surface, where the background or the inside of the model shows through?",
     "yes": "a hole, gap or missing piece of surface is visible", "no": "the surface is closed everywhere it should be"},
    {"key": "inside_out", "ja": "面の裏返り", "en": "Inside-out faces",
     "q": "Is there a patch of the surface that is rendered wrongly as if inside-out: it looks unlit, hollow or see-through where a solid outer surface should be (not counting the inner side of hair, clothing, eye sockets, mouth or the neck cut)?",
     "yes": "some faces look inside-out, hollow or see-through", "no": "all parts look solid from the outside"},
    {"key": "flicker", "ja": "重なってちらつく所", "en": "Overlapping / flickering",
     "q": "Are two surfaces overlapping in the same place, producing striped, speckled or jagged interleaving patterns (z-fighting)?",
     "yes": "striped or speckled interleaving of two surfaces is visible", "no": "no such interleaving pattern"},
    {"key": "spike", "ja": "飛び出した網", "en": "Spikes / stray polygons",
     "q": "Are there stretched spikes, shards, or stray polygons sticking out from the model that are clearly not part of the design?",
     "yes": "stray spikes or shards are visible", "no": "no stray geometry"},
    {"key": "texture", "ja": "テクスチャの伸び・つなぎ目", "en": "Texture stretch / seam",
     "q": "Is the texture visibly smeared or stretched into streaks, or is there a hard seam line where the colors or pattern suddenly do not match?",
     "yes": "a smeared/stretched texture or a mismatched seam is visible", "no": "the texture looks continuous and evenly mapped"},
    {"key": "floating", "ja": "浮いた・貼りつけた部品", "en": "Floating / pasted-on part",
     "q": "Is there a part (for example an eye, eyebrow, ear, hair piece or accessory) that floats away from the body with a visible gap, or looks like a flat sticker pasted on top of the surface?",
     "yes": "a part floats with a gap or looks pasted on", "no": "all parts sit naturally on the body"},
    {"key": "dark_stain", "ja": "影の黒いしみ", "en": "Black stains",
     "q": "Are there black or very dark blotches or smudges that look like a rendering or shading error rather than intended color, hair, eyes or a natural shadow?",
     "yes": "an unnatural black or dark blotch is visible", "no": "dark areas all look intended"},
    {"key": "asymmetry", "ja": "左右のちがい", "en": "Left/right mismatch", "tags": ["front"],
     "q": "Seen from the front, is one side of the model clearly different in shape or position from the other side in a way that looks like a mistake (for example one eye, ear, cheek or shoulder misplaced or deformed)?",
     "yes": "one side is clearly mismatched with the other", "no": "both sides match (or the differences look intended)"},
]

BASE_CONTEXT = ("This is a render of a 3D character model in a simple viewer, on a plain background, lit by a fixed light. "
                "Judge only technical rendering or modeling defects that a 3D artist would fix. "
                "Do not judge art style, proportions, anatomy, or whether the character is attractive. "
                "Stylized shading, outlines, hair strands and eye highlights are intended. "
                "Openings that belong to the design are normal: eye sockets, the inside of the mouth, the cut at the neck, "
                "and the inner side of hair or clothing seen from below or behind. ")

STOP_CODES = {401: "auth", 402: "payment", 403: "denied", 429: "quota"}

_lock = threading.RLock()
_running = {}  # version id -> thread


def settings(cfg):
    a = dict(DEFAULTS)
    a.update(cfg.get("ai") or {})
    qs = a.get("questions") or DEFAULT_QUESTIONS
    a["questions"] = [q for q in qs if q.get("key") and q.get("q") and not q.get("off")]
    return a


def key_present(a):
    return bool(os.environ.get(a["key_env"] or "GEMINI_API_KEY"))


def status(cfg):
    a = settings(cfg)
    on = a["enabled"] is not False and key_present(a)
    return {
        "enabled": on,
        "auto": bool(a["auto"]) and on,
        "image_size": int(a["image_size"]),
        "max_calls": int(a["max_calls_per_check"]),
        "threshold": a["threshold"],
        "questions": [{"key": q["key"], "ja": q.get("ja") or q["key"], "en": q.get("en") or q["key"]} for q in a["questions"]],
    }


def _safe_name(s):
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in s)[:80]


def result_path(ai_dir, vid):
    return os.path.join(ai_dir, _safe_name(vid), "result.json")


def read_result(ai_dir, vid):
    try:
        with open(result_path(ai_dir, vid), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write(fp, obj):
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp + ".part", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(fp + ".part", fp)


def _usage(ai_dir, add=0):
    """Calls made today (local date), kept in data/ai/usage.json."""
    fp = os.path.join(ai_dir, "usage.json")
    today = datetime.date.today().isoformat()
    try:
        with open(fp, encoding="utf-8") as f:
            u = json.load(f)
    except Exception:
        u = {}
    if u.get("day") != today:
        u = {"day": today, "calls": 0}
    if add:
        u["calls"] += add
        _write(fp, u)
    return u["calls"]


def call_decision(a, image_b64, mime, text, questions):
    """One request: one picture, every question. Returns ({key: probability_yes}, None) or (None, error dict)."""
    body = {
        "model": a["model"],
        "input": [{"type": "text", "text": text}, {"type": "image", "mime_type": mime, "data": image_b64}],
        "questions": {q["key"]: {"type": "noul", "instructions": q["q"],
                                 "criteria": {"true_description": q.get("yes", "yes"), "false_description": q.get("no", "no")}}
                      for q in questions},
    }
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode("utf-8"), method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "x-goog-api-key": os.environ.get(a["key_env"] or "GEMINI_API_KEY", ""),
        "User-Agent": "miru",
    })
    try:
        with urllib.request.urlopen(req, timeout=float(a["timeout_sec"])) as r:
            res = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        msg = ""
        try:
            msg = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")[:300]
        except Exception:
            pass
        return None, {"code": e.code, "kind": STOP_CODES.get(e.code, "http"), "message": msg}
    except Exception as e:  # network, timeout
        return None, {"code": None, "kind": "network", "message": type(e).__name__}
    out = {}
    for k, ans in (res.get("answers") or {}).items():
        p = ans.get("noul")
        if p is not None:
            out[k] = {"p": round(float(p), 4), "conf": ans.get("confidence")}
    return out, None


def start_check(cfg, ai_dir, vid, version_name, shots, log=print):
    """shots: [{name, tags, view, image(dataURL)}]. Runs in the background; progress goes to result.json."""
    a = settings(cfg)
    if a["enabled"] is False or not key_present(a):
        return {"error": "disabled"}
    with _lock:
        t = _running.get(vid)
        if t and t.is_alive():
            return {"error": "running"}
        if _usage(ai_dir) >= int(a["max_calls_per_day"]):
            return {"error": "day_limit"}  # keep the last result as it is
        d = os.path.join(ai_dir, _safe_name(vid))
        os.makedirs(d, exist_ok=True)
        saved = []
        for s in shots[:64]:
            img = s.get("image") or ""
            if not img.startswith("data:image/"):
                continue
            head, b64 = img.split(",", 1)
            mime = "image/png" if "png" in head else "image/jpeg"
            fn = _safe_name(s.get("name") or str(len(saved))) + (".png" if mime == "image/png" else ".jpg")
            with open(os.path.join(d, fn), "wb") as f:
                f.write(base64.b64decode(b64))
            saved.append({"name": s.get("name"), "tags": s.get("tags") or [], "view": s.get("view"),
                          "label": s.get("label") or s.get("name"), "file": fn, "mime": mime, "b64": b64})
        res = {"version": vid, "dir": _safe_name(vid), "version_name": version_name, "state": "running", "started": time.time(),
               "model": a["model"], "threshold": a["threshold"], "calls": 0, "planned": min(len(saved), int(a["max_calls_per_check"])),
               "shots": [], "stop": None}
        _write(result_path(ai_dir, vid), res)
        t = threading.Thread(target=_run, args=(a, ai_dir, vid, saved, res, log), daemon=True)
        _running[vid] = t
        t.start()
    return {"ok": True, "planned": res["planned"]}


def _run(a, ai_dir, vid, saved, res, log):
    fp = result_path(ai_dir, vid)
    limit = int(a["max_calls_per_check"])
    day_limit = int(a["max_calls_per_day"])
    th = float(a["threshold"])
    extra = (a.get("context") or "").strip()
    try:
        for s in saved:
            if res["calls"] >= limit:
                res["stop"] = {"kind": "limit", "code": None, "message": ""}
                break
            if _usage(ai_dir) >= day_limit:
                res["stop"] = {"kind": "day_limit", "code": None, "message": ""}
                break
            qs = [q for q in a["questions"] if not q.get("tags") or set(q["tags"]) & set(s["tags"])]
            if not qs:
                continue
            text = BASE_CONTEXT + "View: " + (s["label"] or "") + ". " + extra
            ans, err = call_decision(a, s["b64"], s["mime"], text, qs)
            res["calls"] += 1
            _usage(ai_dir, 1)
            if err:
                log("ai check stopped:", err["kind"], err["code"] or "")
                res["stop"] = err
                if err["kind"] in ("auth", "payment", "denied", "quota"):
                    break  # do not spend the rest
                if err["kind"] == "network":
                    break
                continue
            hits = [{"key": k, "p": v["p"]} for k, v in ans.items() if v["p"] >= th]
            hits.sort(key=lambda h: -h["p"])
            res["shots"].append({"name": s["name"], "label": s["label"], "tags": s["tags"], "view": s["view"],
                                 "image": s["file"], "answers": ans, "hits": hits})
            _write(fp, res)
    except Exception as e:
        res["stop"] = {"kind": "error", "code": None, "message": type(e).__name__}
        log("ai check error", type(e).__name__)
    res["state"] = "done"
    res["finished"] = time.time()
    _write(fp, res)
    log("ai check done", vid, "calls", res["calls"], "flagged", sum(1 for s in res["shots"] if s["hits"]))
