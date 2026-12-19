"""Check the checkout without using live credentials or writing project files."""

import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def main():
    env = {k: v for k, v in os.environ.items() if not k.startswith("LATCH_")}
    for command in (["build_console.py", "--check"],
                    ["-m", "unittest", "discover", "-q"], ["-m", "latch", "demo"],
                    ["-m", "latch", "suite", "examples/suite.json", "--require-all"],
                    ["reference_run.py"], ["evaluate_policy.py"]):
        subprocess.run([sys.executable, "-B", *command], env=env, cwd=ROOT, check=True)
    for path in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if target.startswith(("https://", "#")):
                continue
            linked = (path.parent / target.split("#", 1)[0]).resolve()
            if not linked.is_relative_to(ROOT) or not linked.exists():
                raise SystemExit(f"Broken documentation link in {path.name}: {target}")
    print("Offline release checks passed.")


if __name__ == "__main__":
    main()
