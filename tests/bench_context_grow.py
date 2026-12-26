"""Run the context-grow fixture tasks against a Kirat checkout with canned model replies.
Usage: python3 tests/bench_file_blocks.py [--kirat path/to/kirat.py]   (no live model needed)"""
import argparse, contextlib, http.server, json, os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path

HERE = Path(__file__).resolve().parent / "bench_context_grow"


@contextlib.contextmanager
def server(replies):
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            request = self.rfile.read(int(self.headers["Content-Length"])).decode()
            # first canned reply whose "when" text appears in the prompt; null matches anything
            reply = next(r["reply"] for r in replies if r["when"] is None or r["when"] in json.loads(request)["messages"][-1]["content"])
            body = json.dumps({"message": {"content": reply}}).encode()
            self.send_response(200); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), H) as s:
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            yield str(s.server_port)
        finally:
            s.shutdown()


def run(kirat, task, extra=()):
    spec = json.loads((task / "task.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "p"
        shutil.copytree(task / "repo", root)
        (root / "super-singh.json").write_text(json.dumps({"commands": {"verify": [sys.executable, "check.py"]}}))
        with server(json.loads((task / "replies.json").read_text())) as port:
            r = subprocess.run([sys.executable, str(kirat), "--root", str(root), "repair", spec["prompt"],
                                "--scope", spec["scope"], "--read", spec["read"], "--test", "verify",
                                "--approve", "--model", "canned", "--port", port, "--rounds", "3", *extra],
                               capture_output=True, text=True, timeout=60)
        passed = subprocess.run([sys.executable, "check.py"], cwd=root, capture_output=True).returncode == 0
        return passed and r.returncode == 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--no-grow", action="store_true", help="pass --no-grow (measures the feature off)")
    p.add_argument("--kirat", default=str(Path(__file__).resolve().parents[1] / "kirat.py"))
    args = p.parse_args()
    tasks = sorted(d for d in HERE.iterdir() if d.is_dir())
    wins = 0
    for t in tasks:
        ok = run(Path(args.kirat), t, ['--no-grow'] if args.no_grow else [])
        wins += ok
        print(f"{t.name}: {'PASS' if ok else 'FAIL'}")
    print(f"passed {wins}/{len(tasks)}")
    return 0 if wins == len(tasks) else 1


if __name__ == "__main__":
    sys.exit(main())
