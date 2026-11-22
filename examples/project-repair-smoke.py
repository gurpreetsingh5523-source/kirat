"""Exercise two local, synthetic project repairs from plain-language tasks."""
import argparse
import difflib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().parents[1] / "kirat.py"
FIXTURES = (
    (
        "Original two-module price task",
        {
            "price.py": "def total(price, quantity):\n    return price + quantity\n",
            "label.py": 'def label(total):\n    return f"Total {total}"\n',
        },
        'from src.price import total\nfrom src.label import label\n'
        'assert (total(7, 3), label(21)) == (21, "Total: 21")\n'
        'assert (total(7, 0), label(0)) == (0, "Total: 0")\n',
        "Fix the total calculation to multiply unit price by quantity, and put a colon after Total in the display label.",
    ),
    (
        "Held-out time conversion and display task",
        {
            "conversion.py": "def minutes_to_seconds(minutes):\n    return minutes * 100\n",
            "display.py": 'def clock(hours, minutes):\n    return f"{hours}:{minutes}"\n',
        },
        'from src.conversion import minutes_to_seconds\nfrom src.display import clock\n'
        'assert minutes_to_seconds(2) == 120\nassert minutes_to_seconds(0) == 0\n'
        'assert clock(3, 7) == "03:07"\nassert clock(12, 59) == "12:59"\n',
        "Correct the minutes-to-seconds conversion and make the clock display use two digits for both hours and minutes.",
    ),
)


def exercise(fixture, models):
    label, sources, check, prompt = fixture
    with tempfile.TemporaryDirectory(prefix="kirat-project-smoke-") as directory:
        root = Path(directory)
        (root / "src").mkdir()
        for name, body in sources.items():
            (root / "src" / name).write_text(body, encoding="utf-8")
        (root / "check.py").write_text(check, encoding="utf-8")
        command = [sys.executable, "check.py"]
        (root / "kirat.json").write_text(json.dumps({"commands": {"verify": command}}))
        print(f"\n=== {label} ===\nTask: {prompt}", flush=True)
        baseline = subprocess.run(command, cwd=root, capture_output=True, text=True)
        print("Independent baseline exit:", baseline.returncode, flush=True)
        argv = [sys.executable, str(CLI), "--root", directory, "repair", prompt,
                "--scope", "src/*.py", "--read", "check.py", "--test", "verify",
                "--rounds", "3", "--timeout", "25"]
        for model in models:
            argv.extend(["--model", model])
        refused = subprocess.run(argv, capture_output=True, text=True)
        unchanged_before = all((root / "src" / name).read_text() == text
                               for name, text in sources.items())
        print("Unapproved attempt exit:", refused.returncode, refused.stderr.strip(), flush=True)
        if refused.returncode != 1 or "--approve" not in refused.stderr or not unchanged_before:
            return False
        result = subprocess.run([*argv, "--approve"])
        changed = 0
        for name, before in sources.items():
            after = (root / "src" / name).read_text(encoding="utf-8")
            changed += before != after
            print("".join(difflib.unified_diff(
                before.splitlines(keepends=True), after.splitlines(keepends=True),
                fromfile=f"a/src/{name}", tofile=f"b/src/{name}")), end="")
        final = subprocess.run(command, cwd=root, capture_output=True, text=True)
        test_unchanged = (root / "check.py").read_text(encoding="utf-8") == check
        print(f"Independent final exit: {final.returncode}; changed files: {changed}; "
              f"test unchanged: {test_unchanged}", flush=True)
        return (baseline.returncode == 1 and "AssertionError" in baseline.stderr
                and result.returncode == 0 and changed == len(sources)
                and test_unchanged and final.returncode == 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append")
    args = parser.parse_args()
    results = [exercise(fixture, args.model or ["qwen2.5-coder:7b"]) for fixture in FIXTURES]
    smoke_exit = 0 if all(results) else 1
    print(f"Smoke harness exit: {smoke_exit}", flush=True)
    sys.exit(smoke_exit)
