# miru3D server: serves the viewer, exports watched .blend files with Blender,
# and stores the marks you click. Listens on 127.0.0.1 only.
#
#   python server.py [--port N] [--config path] [--watch path ...]
import argparse, base64, datetime, json, mimetypes, os, re, shutil, subprocess, sys, threading, time, traceback, uuid, glob
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, unquote, parse_qs

import ai_check

VERSION = "0.2.0"
ROOT = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ROOT, "web")

ap = argparse.ArgumentParser(description="miru3D " + VERSION + ": look at a .blend in the browser and leave marks for an AI")
ap.add_argument("--version", action="version", version="miru3D " + VERSION)
ap.add_argument("--port", type=int, default=None)
ap.add_argument("--config", default=None, help="config file (default: config.json, else config.example.json)")
ap.add_argument("--watch", action="append", default=[], help=".blend file or folder to watch (repeatable)")
ARGS = ap.parse_args()

if ARGS.config:
    CFG_PATH = os.path.abspath(ARGS.config)
elif os.path.exists(os.path.join(ROOT, "config.json")):
    CFG_PATH = os.path.join(ROOT, "config.json")
else:
    CFG_PATH = os.path.join(ROOT, "config.example.json")
CFG_DIR = os.path.dirname(CFG_PATH)


def load_cfg():
    with open(CFG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    for w in ARGS.watch:
        cfg.setdefault("watch", []).append({"label": os.path.splitext(os.path.basename(os.path.normpath(w)))[0], "path": w})
    return cfg


def rel(p):
    """Paths in the config may be relative to the config file."""
    p = os.path.expanduser(p)
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(CFG_DIR, p))


_cfg0 = load_cfg()
DATA = rel(_cfg0.get("data_dir", "data"))
VER_DIR = os.path.join(DATA, "versions")
TEX_DIR = os.path.join(DATA, "tex")
MARK_DIR = os.path.join(DATA, "marks")
MARKS_JSONL = os.path.join(DATA, "marks.jsonl")
VERSIONS_JSON = os.path.join(DATA, "versions.json")
TASKS_JSON = os.path.join(DATA, "tasks.json")
LOOK_JSON = os.path.join(DATA, "look.json")
LOG = os.path.join(DATA, "server.log")
AI_DIR = os.path.join(DATA, "ai")
for d in (VER_DIR, TEX_DIR, MARK_DIR, AI_DIR):
    os.makedirs(d, exist_ok=True)

lock = threading.RLock()
state = {"versions": [], "queue": [], "current": None, "last_error": None}


def log(*a):
    line = datetime.datetime.now().strftime("%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def find_blender(cfg):
    cands = [cfg.get("blender") or "", os.environ.get("MIRU_BLENDER", ""), shutil.which("blender") or ""]
    if os.name == "nt":
        found = []
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
            if base:
                found += glob.glob(os.path.join(base, "Blender Foundation", "Blender*", "blender.exe"))

        def ver(p):
            m = re.search(r"Blender\s*([\d.]+)", p)
            return [int(x) for x in m.group(1).split(".") if x] if m else [0]
        cands += sorted(found, key=ver, reverse=True)
    elif sys.platform == "darwin":
        cands.append("/Applications/Blender.app/Contents/MacOS/Blender")
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def load_versions():
    if os.path.exists(VERSIONS_JSON):
        try:
            with open(VERSIONS_JSON, encoding="utf-8") as f:
                state["versions"] = json.load(f)
        except Exception:
            state["versions"] = []
    state["versions"] = [v for v in state["versions"] if os.path.exists(os.path.join(VER_DIR, v["id"], "model.gltf"))]


def save_versions():
    tmp = VERSIONS_JSON + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state["versions"], f, ensure_ascii=False, indent=1)
    os.replace(tmp, VERSIONS_JSON)


def safe(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", s)


def vid_for(label, path, mtime):
    stem = os.path.splitext(os.path.basename(path))[0]
    return f"{safe(label)}__{safe(stem)}__{datetime.datetime.fromtimestamp(mtime).strftime('%m%d_%H%M%S')}"


def same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def known(path, mtime, size):
    for v in state["versions"]:
        if same(v["src"], path) and abs(v["src_mtime"] - mtime) < 0.5 and v["src_size"] == size:
            return True
    for q in state["queue"] + ([state["current"]] if state["current"] else []):
        if same(q["src"], path) and abs(q["src_mtime"] - mtime) < 0.5:
            return True
    return False


# ---------------- watcher ----------------
seen = {}    # path -> (mtime, size, first time seen with this mtime/size)
failed = {}  # (path, mtime) -> count


def scan(w, ign):
    out = []
    p = rel(w["path"])
    if os.path.isfile(p):
        files = [p]
    elif os.path.isdir(p):
        if w.get("recursive"):
            files = []
            for root, dirs, fs in os.walk(p):
                dirs[:] = [d for d in dirs if not ign.search(d)]
                files += [os.path.join(root, f) for f in fs]
        else:
            files = [os.path.join(p, f) for f in os.listdir(p)]
    else:
        return out
    for fp in files:
        fn = os.path.basename(fp)
        if not fn.lower().endswith(".blend") or ign.search(fn):
            continue
        try:
            st = os.stat(fp)
        except OSError:
            continue
        out.append((fp, st.st_mtime, st.st_size))
    return out


def watcher():
    first = {}
    while True:
        cfg = {}
        try:
            cfg = load_cfg()
            ign = re.compile(cfg.get("ignore_re", r"@"))
            settle = cfg.get("settle_sec", 6)
            now = time.time()
            for w in cfg.get("watch", []):
                files = scan(w, ign)
                key = rel(w["path"])
                if key not in first:
                    # First look at a folder: only the newest N files, not its whole history.
                    files.sort(key=lambda t: t[1], reverse=True)
                    first[key] = set(f[0] for f in files[cfg.get("initial_latest_per_folder", 3):])
                skip_old = first[key]
                for fp, mt, sz in files:
                    if fp in skip_old:
                        prev = seen.get(fp)
                        if prev and (prev[0] != mt or prev[1] != sz):
                            skip_old.discard(fp)  # an old file was saved again: look at it
                        else:
                            seen[fp] = (mt, sz, now)
                            continue
                    prev = seen.get(fp)
                    if prev is None or prev[0] != mt or prev[1] != sz:
                        seen[fp] = (mt, sz, now)
                        continue
                    # Wait until the file stopped changing (Blender may still be writing it).
                    if now - prev[2] < settle or now - mt < settle:
                        continue
                    if failed.get((fp, mt), 0) >= 2:
                        continue
                    with lock:
                        if not known(fp, mt, sz):
                            state["queue"].append({"src": fp, "src_mtime": mt, "src_size": sz, "label": w.get("label", "x")})
                            state["queue"].sort(key=lambda q: q["src_mtime"])
                            log("queue", fp)
        except Exception:
            log("watch error", traceback.format_exc())
        time.sleep(cfg.get("poll_sec", 3))


def exporter():
    while True:
        job = None
        with lock:
            if state["queue"]:
                job = state["queue"].pop(-1)  # newest first
                state["current"] = job
        if job is None:
            time.sleep(1)
            continue
        try:
            run_export(job)
        except Exception:
            log("export error", traceback.format_exc())
        with lock:
            state["current"] = None


def run_export(job):
    cfg = load_cfg()
    blender = find_blender(cfg)
    if not blender:
        state["last_error"] = {"src": job["src"], "rc": None, "log": "Blender not found: set \"blender\" in config.json", "at": time.time()}
        failed[(job["src"], job["src_mtime"])] = 99
        log("Blender not found. Set \"blender\" in config.json or the MIRU_BLENDER environment variable.")
        return
    vid = vid_for(job["label"], job["src"], job["src_mtime"])
    out = os.path.join(VER_DIR, vid)
    tmp = out + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    cmd = [blender, "-b", "--factory-startup", "-t", str(cfg.get("blender_threads", 4)), job["src"],
           "--python", os.path.join(ROOT, "export_blend.py"), "--", tmp, TEX_DIR, CFG_PATH]
    log("export start", vid)
    t0 = time.time()
    flags = (0x00004000 | 0x08000000) if os.name == "nt" else 0  # below-normal priority, no console window
    with open(os.path.join(tmp, "export.log"), "w", encoding="utf-8", errors="replace") as lf:
        p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, creationflags=flags)
        try:
            rc = p.wait(timeout=cfg.get("export_timeout_sec", 900))
        except subprocess.TimeoutExpired:
            p.kill()  # only the process we started
            rc = -1
    if not (rc == 0 and os.path.exists(os.path.join(tmp, "model.gltf"))):
        key = (job["src"], job["src_mtime"])
        failed[key] = failed.get(key, 0) + 1
        state["last_error"] = {"src": job["src"], "rc": rc, "log": os.path.join(tmp, "export.log"), "at": time.time()}
        log("export FAILED", vid, rc, "see", os.path.join(tmp, "export.log"))
        return
    shutil.rmtree(out, ignore_errors=True)
    os.replace(tmp, out)
    meta = {}
    try:
        with open(os.path.join(out, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except Exception:
        pass
    entry = {
        "id": vid, "label": job["label"], "name": os.path.basename(job["src"]),
        "src": job["src"], "src_mtime": job["src_mtime"], "src_size": job["src_size"],
        "exported_at": time.time(), "seconds": round(time.time() - t0, 1),
        "blink": meta.get("blink"), "warnings": meta.get("warnings", []), "parts": meta.get("parts", []),
    }
    with lock:
        state["versions"] = [v for v in state["versions"] if v["id"] != vid] + [entry]
        state["versions"].sort(key=lambda v: v["src_mtime"])
        save_versions()
    log("export ok", vid, entry["seconds"], "s", ("warnings: " + "; ".join(entry["warnings"])) if entry["warnings"] else "")


# ---------------- reference pictures (optional) ----------------
def refs():
    cfg = load_cfg()
    return [dict(r, path=rel(r["path"])) for r in cfg.get("references", []) if r.get("key") and r.get("path")]


# ---------------- marks ----------------
def read_jsonl(fp):
    rows = []
    if os.path.exists(fp):
        with open(fp, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
    return rows


def read_json(fp, default):
    try:
        with open(fp, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


ALLOWED_HOSTS = re.compile(r"^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$")


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(b)

    def send_file(self, fp, cache=False):
        if not os.path.isfile(fp):
            return self.send_error(404)
        ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
        if fp.endswith((".js", ".mjs")):
            ctype = "text/javascript; charset=utf-8"
        elif fp.endswith(".gltf"):
            ctype = "model/gltf+json"
        elif fp.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(os.path.getsize(fp)))
        self.send_header("Cache-Control", "max-age=86400" if cache else "no-cache")
        self.end_headers()
        with open(fp, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 1 << 20)

    @staticmethod
    def under(base, sub):
        fp = os.path.normpath(os.path.join(base, sub))
        return fp if fp.startswith(os.path.normpath(base) + os.sep) else None

    def host_ok(self):
        # Refuse requests that arrive under another host name (DNS rebinding).
        return bool(ALLOWED_HOSTS.match(self.headers.get("Host", "")))

    def do_GET(self):
        if not self.host_ok():
            return self.send_error(403)
        path = unquote(urlparse(self.path).path)
        try:
            if path in ("/", "/index.html"):
                return self.send_file(os.path.join(WEB_DIR, "index.html"))
            if path == "/api/versions":
                with lock:
                    cur = state["current"]
                    return self.send_json({
                        "versions": state["versions"],
                        "queue": [os.path.basename(q["src"]) for q in state["queue"]],
                        "current": os.path.basename(cur["src"]) if cur else None,
                        "last_error": state["last_error"],
                    })
            if path == "/api/info":
                return self.send_json({"version": VERSION, "data_dir": DATA, "marks_jsonl": MARKS_JSONL})
            if path == "/api/refs":
                cfg = load_cfg()
                return self.send_json({"refs": [{k: v for k, v in r.items() if k != "path"} for r in refs()],
                                       "frame": cfg.get("reference_frame")})
            if path.startswith("/api/ref/"):
                key = path[len("/api/ref/"):]
                for r in refs():
                    if r["key"] == key:
                        return self.send_file(r["path"])
                return self.send_error(404)
            if path == "/api/marks":
                return self.send_json({"rows": read_jsonl(MARKS_JSONL)})
            if path == "/api/ai/status":
                return self.send_json(ai_check.status(load_cfg()))
            if path == "/api/ai/result":
                vid = (parse_qs(urlparse(self.path).query).get("v") or [""])[0]
                return self.send_json({"result": ai_check.read_result(AI_DIR, vid) if vid else None})
            if path == "/api/board":
                return self.send_json({"tasks": read_json(TASKS_JSON, []), "look": read_json(LOOK_JSON, [])})
            for prefix, base, cache in (("/web/", WEB_DIR, path.startswith("/web/lib/")), ("/versions/", VER_DIR, False),
                                        ("/tex/", TEX_DIR, True), ("/marks/", MARK_DIR, False),
                                        ("/ai/", AI_DIR, False)):
                if path.startswith(prefix):
                    fp = self.under(base, path[len(prefix):])
                    return self.send_file(fp, cache) if fp else self.send_error(403)
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def do_POST(self):
        if not self.host_ok():
            return self.send_error(403)
        # JSON only: a cross-site form post cannot set this without a CORS preflight, which we never answer.
        if not (self.headers.get("Content-Type", "").split(";")[0].strip() == "application/json"):
            return self.send_error(415)
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", "0") or 0)
        if n > 60 * 1024 * 1024:
            return self.send_error(413)
        try:
            data = json.loads((self.rfile.read(n) if n else b"{}").decode("utf-8"))
        except Exception:
            return self.send_json({"error": "json"}, 400)
        if u.path == "/api/marks":
            sid = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
            img = data.pop("image", None)
            row = {"id": sid, "time": datetime.datetime.now().isoformat(timespec="seconds")}
            row.update({k: v for k, v in data.items() if k not in ("id", "time")})
            if isinstance(img, str) and img.startswith("data:image/"):
                head, b64 = img.split(",", 1)
                fn = f"{sid}.{'jpg' if 'jpeg' in head else 'png'}"
                with open(os.path.join(MARK_DIR, fn), "wb") as f:
                    f.write(base64.b64decode(b64))
                row["image"] = f"marks/{fn}"
            with lock:
                with open(MARKS_JSONL, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            log("mark", sid, row.get("part"), row.get("note", ""))
            return self.send_json(row)
        if u.path == "/api/snap":
            img = data.get("image", "")
            if not img.startswith("data:image/png"):
                return self.send_json({"error": "png only"}, 400)
            fn = "snap_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".png"
            with open(os.path.join(MARK_DIR, fn), "wb") as f:
                f.write(base64.b64decode(img.split(",", 1)[1]))
            return self.send_json({"image": f"marks/{fn}"})
        if u.path == "/api/ai/check":
            vid = data.get("version") or ""
            v = next((x for x in state["versions"] if x["id"] == vid), None)
            if not v:
                return self.send_json({"error": "no such version"}, 404)
            r = ai_check.start_check(load_cfg(), AI_DIR, vid, v["name"], data.get("shots") or [], log)
            return self.send_json(r, 200 if r.get("ok") else 409)
        if u.path == "/api/marks/delete":
            sid = data.get("id")
            with lock:
                rows = read_jsonl(MARKS_JSONL)
                keep = [r for r in rows if r.get("id") != sid]
                gone = [r for r in rows if r.get("id") == sid]
                tmp = MARKS_JSONL + ".part"
                with open(tmp, "w", encoding="utf-8") as f:
                    for r in keep:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                os.replace(tmp, MARKS_JSONL)
                # Deleted marks are moved aside, not destroyed.
                dd = os.path.join(MARK_DIR, "deleted")
                for r in gone:
                    if r.get("image"):
                        src = os.path.join(DATA, r["image"])
                        if os.path.exists(src):
                            os.makedirs(dd, exist_ok=True)
                            shutil.move(src, os.path.join(dd, os.path.basename(src)))
                    with open(os.path.join(DATA, "marks_deleted.jsonl"), "a", encoding="utf-8") as f:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
            return self.send_json({"ok": True, "deleted": len(gone)})
        self.send_error(404)


def main():
    cfg = load_cfg()
    port = ARGS.port or int(cfg.get("port", 5899))
    load_versions()
    srv = None
    for p in range(port, port + 10):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), H)
            port = p
            break
        except OSError:
            continue
    if srv is None:
        log("no free port")
        sys.exit(1)
    srv.daemon_threads = True
    b = find_blender(cfg)
    log("config", CFG_PATH)
    log("blender", b or "NOT FOUND (set \"blender\" in config.json)")
    log("ai check", "on" if ai_check.status(cfg)["enabled"] else "off (no API key, or \"ai.enabled\" is false)")
    for w in cfg.get("watch", []):
        log("watch", rel(w["path"]), "" if os.path.exists(rel(w["path"])) else "(does not exist yet)")
    threading.Thread(target=watcher, daemon=True).start()
    threading.Thread(target=exporter, daemon=True).start()
    log(f"miru3D {VERSION} http://127.0.0.1:{port}/  pid={os.getpid()}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
