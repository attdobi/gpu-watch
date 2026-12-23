"""Commit price limits separately from local delivery details."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "settings.json").read_text())
local = ROOT / "settings.local.json"
POSTAL_CODE = json.loads(local.read_text()).get("postal_code") if local.is_file() else None
if POSTAL_CODE is not None and not re.fullmatch(r"[0-9]{5}", POSTAL_CODE):
    raise ValueError("Set postal_code to a five-digit string or omit it")
