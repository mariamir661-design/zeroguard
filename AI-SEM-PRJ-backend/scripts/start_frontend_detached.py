from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2] / "zeroguard-frontend"
PYTHON = Path(r"C:\Users\AK\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe")
LOG_DIR = Path(r"C:\Users\AK\Desktop\AI-SEM-PRJ\logs")


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out = (LOG_DIR / "frontend_detached.out.log").open("ab")
    err = (LOG_DIR / "frontend_detached.err.log").open("ab")
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        [str(PYTHON), "-m", "http.server", "5500", "--bind", "127.0.0.1"],
        cwd=str(ROOT),
        stdout=out,
        stderr=err,
        stdin=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    print(proc.pid)


if __name__ == "__main__":
    main()
