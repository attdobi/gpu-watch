"""Manage a single GPU Watch LaunchAgent for the signed-in macOS user."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile

LABEL = "local.blackwell.gpuwatch"
LEGACY_LABEL = "com.attdobi.gpu-watch"
ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv/bin/python"
WATCH = ROOT / "watch.py"
PLIST = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
DOMAIN = f"gui/{os.getuid()}"
SERVICE = f"{DOMAIN}/{LABEL}"
CADENCES = {
    "four-hour": "every four hours from midnight local time",
    "daily": "daily at 08:00 local time",
    "fast": "every 15 minutes",
}


def configuration(mode):
    job = {
        "Label": LABEL,
        "ProgramArguments": [str(PYTHON), str(WATCH)],
        "WorkingDirectory": str(ROOT),
        "ProcessType": "Background",
        "StandardOutPath": str(ROOT / "watch.log"),
        "StandardErrorPath": str(ROOT / "errors.log"),
    }
    if mode == "fast":
        job["StartInterval"] = 900
    elif mode == "four-hour":
        job["StartCalendarInterval"] = [{"Hour": hour, "Minute": 0} for hour in range(0, 24, 4)]
    elif mode == "daily":
        job["StartCalendarInterval"] = {"Hour": 8, "Minute": 0}
    else:
        raise ValueError(mode)
    # Only kickstart on explicit install, avoiding duplicate runs from RunAtLoad.
    return job


def launchctl(*args, check=True):
    return subprocess.run(["/bin/launchctl", *args], check=check, text=True, capture_output=True)


def inspect_job():
    """Recognize this checkout's original plist even without WorkingDirectory."""
    if PLIST.is_symlink():
        raise SystemExit(f"Refusing to modify a symlink at {PLIST}")
    old = PLIST.read_bytes() if PLIST.exists() else None
    if old is not None:
        job = plistlib.loads(old)
        if (not isinstance(job, dict) or job.get("Label") != LABEL
                or job.get("WorkingDirectory", str(ROOT)) != str(ROOT)
                or not isinstance(job.get("ProgramArguments"), list)
                or job["ProgramArguments"][1:] != [str(WATCH)]):
            raise SystemExit(f"Another job already uses {PLIST}")
    current = launchctl("print", SERVICE, check=False)
    loaded = current.returncode == 0
    if loaded:
        paths = [line.strip() for line in current.stdout.splitlines() if line.strip().startswith("path = ")]
        if old is None or paths != [f"path = {PLIST}"]:
            raise SystemExit(f"A different job is loaded as {SERVICE}")
    return old, loaded


def write_plist(data):
    with tempfile.NamedTemporaryFile(dir=PLIST.parent, delete=False) as temp:
        temp.write(data)
    try:
        os.replace(temp.name, PLIST)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def configure(mode):
    old, loaded = inspect_job()
    if mode == "stop":
        if loaded:
            launchctl("bootout", SERVICE)
        PLIST.unlink(missing_ok=True)
        print("GPU Watch stopped. Logs and alert history are preserved.")
        return

    legacy = PLIST.with_name(f"{LEGACY_LABEL}.plist")
    if legacy.exists() or launchctl("print", f"{DOMAIN}/{LEGACY_LABEL}", check=False).returncode == 0:
        raise SystemExit(f"Remove the earlier {LEGACY_LABEL} job first to prevent duplicate scans.")
    if not WATCH.is_file() or not os.access(PYTHON, os.X_OK):
        raise SystemExit("Missing watch.py or the virtual environment. Run bash install.sh.")
    if any((ROOT / name).is_symlink() for name in ("watch.log", "errors.log")):
        raise SystemExit("Refusing to write logs through a symlink.")
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    data = plistlib.dumps(configuration(mode))
    if not loaded or old != data:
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
    # Without -k a running scan is left alone.
    launchctl("kickstart", SERVICE)
    launchctl("print", SERVICE)
    print(f"GPU Watch scheduled {CADENCES[mode]}. Immediate scan requested. See watch.log and errors.log.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="four-hour", choices=(*CADENCES, "stop"),
                        help="Select a schedule (default: %(default)s) or stop the job.")
    args = parser.parse_args()
    if sys.platform != "darwin" or os.getuid() == 0:
        parser.error("Run on macOS as your signed-in user without sudo.")
    try:
        configure(args.mode)
    except subprocess.CalledProcessError as exc:
        parser.error(exc.stderr.strip() or str(exc))
    except (OSError, plistlib.InvalidFileException) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
