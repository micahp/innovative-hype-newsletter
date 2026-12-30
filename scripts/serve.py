#!/usr/bin/env python3
"""serve.py — static server for web/ + the manual card-verdict API.

Micah 2026-08-27: grading the cards stays MANUAL. Each card on the pipeline
page gets good/bad buttons; POST /api/verdict appends the verdict to
card_verdicts.jsonl and GET /api/verdicts returns the latest verdict per
card so the page can show its saved state. Verdicts are a LOG: nothing
reads them into prompts or rankings unless he says so.

The collection's editorial inbox (web/inbox.html) uses the same server:
POST /api/decision {id, decision: approved|rejected|pending, note?} appends to
content/decisions.jsonl through scripts/collection.py and rebuilds
web/collection.json, so an approval shows on the public pages at once.

Usage: python3 scripts/serve.py [port]   (default 8099, same as serve.sh)
"""
import json
import os
import sys
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_collection  # noqa: E402
import collection as C  # noqa: E402
WEB = os.path.join(REPO, "web")
VERDICTS = os.path.join(REPO, "card_verdicts.jsonl")
_lock = threading.Lock()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB, **kwargs)

    def log_message(self, fmt, *args):
        # Static hits are noise; API calls are the interesting surface.
        if args and "/api/" in str(args[0]):
            super().log_message(fmt, *args)

    def _read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/verdicts":
            latest = {}
            try:
                with open(VERDICTS) as f:
                    for line in f:
                        try:
                            r = json.loads(line)
                        except ValueError:
                            continue
                        latest[r.get("narrative", "")] = r
            except FileNotFoundError:
                pass
            self._json({"verdicts": latest})
            return
        super().do_GET()

    def _decision(self):
        # Approving publishes. This server listens on 0.0.0.0 for the dev
        # pages, so decisions are taken from loopback only (reach the inbox
        # over an SSH tunnel) unless IH_ALLOW_REMOTE_DECISIONS=1 is set.
        if (self.client_address[0] not in ("127.0.0.1", "::1")
                and os.environ.get("IH_ALLOW_REMOTE_DECISIONS") != "1"):
            self._json({"ok": False, "error": "decisions are accepted from localhost only"}, status=403)
            return
        try:
            row = json.loads(self._read_body())
            item_id = str(row["id"]).strip()
            rec = C.decision_row(item_id, str(row["decision"]).strip(),
                                 str(row.get("note") or "").strip()[:2000], "inbox")
        except Exception:
            self._json({"ok": False, "error": "need JSON {id, decision: approved|rejected|pending, note?}"},
                       status=400)
            return
        with _lock:
            try:
                known = set(C.load_entries()) | set(C.load_posts(C.Report()))
            except C.CollectionError as err:
                self._json({"ok": False, "error": str(err)}, status=500)
                return
            if item_id not in known:
                self._json({"ok": False, "error": f"unknown id {item_id}"}, status=404)
                return
            with open(C.DECISIONS, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            rc = build_collection.main([])
        if rc != 0:
            # The decision is saved; the rebuild failed and printed why.
            self._json({"ok": False, "saved": True, "error": "decision saved, rebuild failed: see server log"},
                       status=500)
            return
        self._json({"ok": True, "decision": rec})

    def do_POST(self):
        if self.path.split("?")[0] == "/api/decision":
            self._decision()
            return
        if self.path.split("?")[0] != "/api/verdict":
            self.send_error(404)
            return
        try:
            row = json.loads(self._read_body())
            narrative = str(row["narrative"]).strip()
            verdict = str(row["verdict"]).strip()
            if not narrative:
                raise ValueError("empty narrative")
            if verdict not in ("good", "bad", "clear"):
                raise ValueError("verdict must be good, bad or clear")
        except Exception:
            self._json({"ok": False, "error": "need JSON {narrative, verdict: good|bad|clear}"},
                       status=400)
            return
        rec = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "narrative": narrative,
            "verdict": verdict,
            "grade": str(row.get("grade") or "")[:8],
            "kicker": str(row.get("kicker") or "")[:80],
        }
        with _lock:
            with open(VERDICTS, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._json({"ok": True})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"serving web/ + verdict API on http://localhost:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
