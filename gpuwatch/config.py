"""Commit price limits separately from local delivery details."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "settings.json").read_text())
CONFIG.setdefault("gb10_max_usd", 4699)
CONFIG.setdefault("studio_discount_percent", 5)
local = ROOT / "settings.local.json"
LOCAL = json.loads(local.read_text()) if local.is_file() else {}
POSTAL_CODE = LOCAL.get("postal_code")
if POSTAL_CODE is not None and not re.fullmatch(r"[0-9]{5}", POSTAL_CODE):
    raise ValueError("Set postal_code to a five-digit string or omit it")

# Optional pair of matching GPUs. Never put the workstation profile in public settings.
WORKSTATION = LOCAL.get("workstation")
if WORKSTATION is not None and not (
        isinstance(WORKSTATION, dict) and isinstance(WORKSTATION.get("card"), str)
        and WORKSTATION["card"].strip() and type(WORKSTATION.get("gb_each")) is int
        and WORKSTATION["gb_each"] > 0):
    raise ValueError("Set workstation.card and a positive integer workstation.gb_each")
