"""murphy CLI.  python cli/murphy.py run <photo> [--quick --plan ... --share]
                                  bench [args passed through to bench runner]
                                  export [--extra files]
                                  share <run_id>"""
import sys, subprocess, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable


def sh(args):
    return subprocess.call([PY, "-I"] + args, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)})


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "run":
        share = "--share" in rest; rest = [a for a in rest if a != "--share"]
        rc = sh(["-m", "server.run_headless"] + rest)
        if rc == 0 and share:
            runs = sorted((ROOT / "runs").glob("*/run.json"), key=lambda p: p.stat().st_mtime)
            if runs:
                rc = sh(["share/make_share.py", runs[-1].parent.name])
        return rc
    if cmd == "bench":
        return sh(["-m", "bench.run"] + rest)
    if cmd == "export":
        return sh(["dataset/export.py"] + rest)
    if cmd == "share":
        return sh(["share/make_share.py"] + rest)
    print("unknown command", cmd); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
