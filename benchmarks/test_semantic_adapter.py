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


def test_typescript_overload_returns_body_separately_from_the_declaration():
    adapter = Path(__file__).with_name("semantic_adapter.cjs")
    sample = {
        "files": {
            "main.ts": "import { read } from './store';\nread(1);",
            "store.ts": (
                "export function read(value: number): number;\n"
                "export function read(value: string): string;\n"
                "export function read(value: number | string) {\n  return value;\n}"
            ),
        },
        "queries": [{"path": "main.ts", "word": "read", "line": 2}],
    }
    output = subprocess.check_output(
        ["node", str(adapter)], input=json.dumps([sample]), text=True, timeout=10
    )
    result = json.loads(output)["results"][0][0]
    assert [(d["path"], d["line"]) for d in result["definitions"]] == [("store.ts", 1)]
    assert result["implementations"] == [{"path": "store.ts", "line": 3, "endLine": 5}]
