from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(r"C:\Users\AK\Desktop\AI-SEM-PRJ")
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
LOG_DIR = ROOT / "logs"


def main() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out = (LOG_DIR / "backend_detached.out.log").open("ab")
    err = (LOG_DIR / "backend_detached.err.log").open("ab")
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010"],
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
