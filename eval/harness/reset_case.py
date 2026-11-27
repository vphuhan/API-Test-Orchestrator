#!/usr/bin/env python3
"""reset_cmd của case cho qadept (docs/features/F11-qadept-run.md): warm reset, không được thì reset đầy đủ.

    python3 eval/harness/reset_case.py --case mealie-multi-eval
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import env  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    c = env.load_case(ap.parse_args().case)
    if env.cmd_reset_warm(c):
        return 0
    try:
        env.cmd_reset(c)
        return 0
    except SystemExit:
        return 1


if __name__ == "__main__":
    sys.exit(main())
