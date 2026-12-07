"""Build the submission ZIP A06_26i-7815_26i-7827.zip next to this script.

Includes Research.pdf (required: the build stops if it is missing), README.md,
Simulation/ and Results/ from the A06_26i-7815_26i-7827 folder. Excludes caches,
virtual environments, editor files and Results/quick/ (pipeline-check output), then lists what went in.

    python make_submission.py
"""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "A06_26i-7815_26i-7827"
SRC = os.path.join(HERE, NAME)
OUT = os.path.join(HERE, NAME + ".zip")
SKIP_DIRS = {"__pycache__", ".venv", "venv", ".git", ".idea", ".vscode", ".pytest_cache"}
SKIP_EXT = {".pyc", ".pyo"}


def main():
    pdf = os.path.join(SRC, "Research.pdf")
    if not os.path.isfile(pdf):
        sys.exit(f"missing {pdf}: export the report first")
    entries = [("Research.pdf", pdf), ("README.md", os.path.join(SRC, "README.md"))]
    for top in ("Simulation", "Results"):
        for root, dirs, files in os.walk(os.path.join(SRC, top)):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS
                             and not (top == "Results" and d == "quick"))
            for f in sorted(files):
                if os.path.splitext(f)[1] in SKIP_EXT:
                    continue
                full = os.path.join(root, f)
                entries.append((os.path.relpath(full, SRC).replace(os.sep, "/"), full))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for arc, full in entries:
            z.write(full, f"{NAME}/{arc}")
    size = os.path.getsize(OUT) / 1024
    print(f"wrote {OUT} ({len(entries)} files, {size:.0f} KiB)")
    for arc, _ in entries:
        print("  ", arc)


if __name__ == "__main__":
    main()
