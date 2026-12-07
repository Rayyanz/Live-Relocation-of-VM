"""Run all correctness checks:  python run_tests.py

Uses only the Python standard library. The log is written to ../Results/test_logs/.
"""
import io
import os
import platform
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    log_dir = os.path.join(HERE, "..", "Results", "test_logs")
    os.makedirs(log_dir, exist_ok=True)
    buf = io.StringIO()
    header = (f"A06 correctness checks  {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
              f"Python {sys.version.split()[0]} on {platform.platform()}\n")
    suite = unittest.defaultTestLoader.discover(os.path.join(HERE, "tests"), top_level_dir=HERE)

    class Tee(io.TextIOBase):
        def write(self, s):
            sys.stdout.write(s)
            buf.write(s)
            return len(s)

    print(header)
    buf.write(header + "\n")
    result = unittest.TextTestRunner(stream=Tee(), verbosity=2).run(suite)
    with open(os.path.join(log_dir, "test_log.txt"), "w", encoding="utf-8") as f:
        f.write(buf.getvalue())
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
