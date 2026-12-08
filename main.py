import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    folder = Path(__file__).resolve().parent
    python = folder / '.venv' / 'Scripts' / 'python.exe'
    if not python.is_file():
        raise SystemExit('Run Setup.ps1 in this folder first.')
    if not os.path.samefile(sys.executable, python):
        command = [str(python), str(folder / 'main.py')] + sys.argv[1:]
        return subprocess.run(command, cwd=folder).returncode

    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke', type=Path, help='Save a preview without opening the camera')
    parser.add_argument('--no-camera', action='store_true')
    args = parser.parse_args()
    from chesscam.app import ChessCam
    app = ChessCam(smoke=args.smoke, no_camera=args.no_camera)
    try:
        app.run()
    finally:
        app.destroy()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
