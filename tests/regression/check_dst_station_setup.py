from pathlib import Path
import sys
from copy import deepcopy
from unittest.mock import patch
from types import SimpleNamespace
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import core.profile as profiles
from core.config import DEFAULT_CONFIG
from core.runtime import TentRuntime

setup = (ROOT / "templates/grow_control_setup.html").read_text()
assert "Sommer- und Winterzeit berücksichtigen" in setup
assert 'DST_KEEP_NIGHT_DURATION:input.checked ? 0 : 1' in setup
for name in ("settings.html", "profiles.html"):
    assert "DST_KEEP_NIGHT_DURATION" not in (ROOT / "templates" / name).read_text()

sample = {key: deepcopy(DEFAULT_CONFIG[key]) for key in profiles.PROFILE_SETTING_KEYS}
sample["DST_KEEP_NIGHT_DURATION"] = 0  # Old saved preset must not override station.
rt = TentRuntime(tent_id="tent_dst", name="DST", config=dict(DEFAULT_CONFIG,
    DST_KEEP_NIGHT_DURATION=1, DST_ANCHOR_OFFSET_MIN=120),
    state=SimpleNamespace(ramp_active=False, live_state={}), state_lock=threading.RLock())
with patch.object(profiles, "PROFILES", {"profiles": {"legacy": sample}}):
    profiles.apply_profile("legacy", runtime=rt)
assert rt.config["DST_KEEP_NIGHT_DURATION"] == 1
assert rt.config["DST_ANCHOR_OFFSET_MIN"] == 120
print("✅ Setup-Schalter, eindeutige Ein/Aus-Zuordnung und Profilwechsel ohne Änderung der Zeitpolitik")
