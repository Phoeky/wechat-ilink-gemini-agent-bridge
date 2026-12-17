"""Stable, no-argument entry point for one foreground iLink poll."""
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    if len(sys.argv) != 1:
        print(json.dumps({'status': 'INVALID_RUNNER_ARGS'}))
        return 2
    root = Path(__file__).resolve().parent
    command = [sys.executable, str(root / 'bridge.py'), 'wait']
    try:
        result = subprocess.run(command, cwd=root, check=False)
    except OSError:
        print(json.dumps({'status': 'RUNNER_ERROR'}))
        return 1
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
