import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_check_survives_non_utf8_console(tmp_path):
    env = {"PYTHONIOENCODING": "cp1252", "PATH": "", "SYSTEMROOT": ""}
    r = subprocess.run([sys.executable, "-m", "flamfisch", "-c", str(tmp_path / "c.yaml"), "check"],
                       cwd=tmp_path, env={**env, "PYTHONPATH": str(ROOT)}, capture_output=True)
    assert b"UnicodeEncodeError" not in r.stderr, r.stderr.decode(errors="replace")
