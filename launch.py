"""Local Windows launcher. Ctrl+C shuts down both services."""
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
for command in ("ffmpeg", "ffprobe", "npm.cmd"):
    if not shutil.which(command):
        sys.exit(f"Install {command} first. See SETUP_WINDOWS.md")
Path("data").mkdir(exist_ok=True)
if not Path("frontend/node_modules/.bin/vite.cmd").exists():
    sys.exit("Run npm.cmd --prefix frontend install")
api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                        "--host", "127.0.0.1", "--port", "8000"], cwd="backend")
try:
    for _ in range(60):
        if api.poll() is not None:
            sys.exit("Backend failed. Check the error above.")
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=1):
                break
        except OSError:
            time.sleep(0.5)
    else:
        sys.exit("API startup timed out")
    subprocess.run(["npm.cmd", "--prefix", "frontend", "run", "dev", "--",
                    "--host", "127.0.0.1", "--strictPort", "--open"], check=True)
finally:
    if api.poll() is None:
        api.terminate()
