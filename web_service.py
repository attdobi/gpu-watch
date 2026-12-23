"""Install or remove the per-user GPU Watch loopback web service on macOS."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

from schedule import DOMAIN, PYTHON, ROOT, launchctl
from serve import ADDRESS

LABEL = "local.blackwell.gpuwatch.web"
SERVICE = f"{DOMAIN}/{LABEL}"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
SCRIPT = ROOT / "serve.py"


def configuration():
    return {
        "Label": LABEL,
        "ProgramArguments": [str(PYTHON), "-I", str(SCRIPT)],
        "WorkingDirectory": str(ROOT),
        "KeepAlive": True,
        "RunAtLoad": True,
    }


def inspect_job():
    if PLIST.is_symlink():
        raise SystemExit(f"Refusing to modify a symlink at {PLIST}")
    old = PLIST.read_bytes() if PLIST.exists() else None
    if old is not None:
        job = plistlib.loads(old)
        if (not isinstance(job, dict) or job.get("Label") != LABEL
                or job.get("WorkingDirectory") != str(ROOT)
                or job.get("ProgramArguments") != configuration()["ProgramArguments"]):
            raise SystemExit(f"Another job already uses {PLIST}")
    current = launchctl("print", SERVICE, check=False)
    loaded = current.returncode == 0
    if loaded:
        lines = {line.strip() for line in current.stdout.splitlines()}
        if old is None or f"path = {PLIST}" not in lines or str(SCRIPT) not in lines:
            raise SystemExit(f"A different job is loaded as {SERVICE}")
    return old, loaded


def write_plist(data):
    with tempfile.NamedTemporaryFile(dir=PLIST.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, PLIST)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def configure(mode):
    old, loaded = inspect_job()
    if mode == "stop":
        if loaded:
            launchctl("bootout", SERVICE)
        PLIST.unlink(missing_ok=True)
        return
    if not SCRIPT.is_file() or not os.access(PYTHON, os.X_OK):
        raise SystemExit("Missing serve.py or the project's virtual environment.")
    subprocess.run([str(PYTHON), "-I", "-c", "import waitress"], check=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    data = plistlib.dumps(configuration())
    if loaded and old == data:
        launchctl("kickstart", "-k", SERVICE)
        return
    if loaded:
        launchctl("bootout", SERVICE)
    try:
        write_plist(data)
        launchctl("bootstrap", DOMAIN, str(PLIST))
    except (OSError, subprocess.CalledProcessError):
        if old is None:
            PLIST.unlink(missing_ok=True)
        else:
            write_plist(old)
            if loaded:
                launchctl("bootstrap", DOMAIN, str(PLIST))
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("install", "stop"))
    args = parser.parse_args()
    if sys.platform != "darwin" or os.getuid() == 0:
        parser.error("Run as your signed-in macOS user without sudo.")
    try:
        configure(args.mode)
    except subprocess.CalledProcessError as exc:
        parser.error((exc.stderr or "").strip() or str(exc))
    except (OSError, plistlib.InvalidFileException) as exc:
        parser.error(str(exc))
    print("Web service stopped." if args.mode == "stop" else f"Web service installed on http://{ADDRESS}/")
