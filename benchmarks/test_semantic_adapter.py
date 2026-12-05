import json
import subprocess
from pathlib import Path


def test_typescript_adapter_rejects_path_escape():
    adapter = Path(__file__).with_name("semantic_adapter.cjs")
    completed = subprocess.run(
        ["node", str(adapter)],
        input=json.dumps([{"files": {"../escape.ts": ""}, "queries": []}]),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert completed.returncode != 0
    assert "Virtual source path is unsupported." in completed.stderr
