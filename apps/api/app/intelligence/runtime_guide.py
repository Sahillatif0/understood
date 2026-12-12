"""Extract how to run, build, test, and configure an unfamiliar repository."""

from __future__ import annotations

import json
import re
import tomllib
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.models import SourceFile

_ENV_PY = re.compile(r"os\.(?:environ(?:\.get)?|getenv)\(\s*['\"]([A-Z][A-Z0-9_]{2,60})['\"]")
_ENV_JS = re.compile(r"(?:process\.env|import\.meta\.env)\.([A-Z][A-Z0-9_]{2,60})\b")
_ENV_EXAMPLE = re.compile(r"^\s*([A-Z][A-Z0-9_]{2,60})\s*=")
_MAKE_TARGET = re.compile(r"^([a-zA-Z0-9_.-]+)\s*:(?!=)")
_COMPOSE_SERVICE = re.compile(r"^  ([a-zA-Z0-9_.-]+):\s*$")


def extract_runtime_guide(db: Session, version_id: UUID) -> dict:
    """Summarize processes, scripts, environment variables (names only), and test setup."""
    files = db.execute(
        select(SourceFile.path, SourceFile.language, SourceFile.text)
        .where(SourceFile.version_id == version_id)
        .order_by(SourceFile.path)
        .limit(600)
    ).all()

    scripts: list[dict] = []
    services: list[dict] = []
    env_vars: dict[str, dict] = {}
    test_suites: list[str] = []
    ci_workflows: list[str] = []

    for path, lang, text in files:
        lower = path.lower()
        name = lower.rsplit("/", 1)[-1]

        if ".github/workflows/" in lower and lower.endswith((".yml", ".yaml")):
            ci_workflows.append(path)
        if any(
            seg in lower.split("/") for seg in ("tests", "test", "__tests__", "spec")
        ) or name.startswith("test_"):
            folder = path.rsplit("/", 1)[0] if "/" in path else "."
            if folder not in test_suites and len(test_suites) < 12:
                test_suites.append(folder)

        if name == "package.json":
            try:
                data = json.loads(text)
            except ValueError:
                data = {}
            if isinstance(data, dict) and isinstance(data.get("scripts"), dict):
                lines = text.splitlines()
                for key, cmd in list(data["scripts"].items())[:16]:
                    if isinstance(key, str) and isinstance(cmd, str):
                        line_no = next(
                            (i + 1 for i, raw in enumerate(lines) if f'"{key}"' in raw), 1
                        )
                        scripts.append(
                            {
                                "name": key,
                                "command": cmd[:180],
                                "source": path,
                                "line": line_no,
                                "runner": "npm",
                            }
                        )

        elif name == "pyproject.toml":
            try:
                data = tomllib.loads(text)
            except (tomllib.TOMLDecodeError, ValueError):
                data = {}
            if isinstance(data, dict):
                py_scripts = data.get("project", {}).get("scripts", {})
                if isinstance(py_scripts, dict):
                    lines = text.splitlines()
                    for key, target in list(py_scripts.items())[:12]:
                        if isinstance(key, str) and isinstance(target, str):
                            line_no = next((i + 1 for i, raw in enumerate(lines) if key in raw), 1)
                            scripts.append(
                                {
                                    "name": key,
                                    "command": target[:180],
                                    "source": path,
                                    "line": line_no,
                                    "runner": "python",
                                }
                            )

        elif name == "makefile":
            for idx, raw in enumerate(text.splitlines()[:120]):
                m = _MAKE_TARGET.match(raw)
                if m and not m.group(1).startswith(".") and len(scripts) < 30:
                    scripts.append(
                        {
                            "name": f"make {m.group(1)}",
                            "command": f"make {m.group(1)}",
                            "source": path,
                            "line": idx + 1,
                            "runner": "make",
                        }
                    )

        elif name in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
            in_services = False
            for idx, raw in enumerate(text.splitlines()[:200]):
                if raw.startswith("services:"):
                    in_services = True
                    continue
                if in_services and raw and not raw.startswith(" ") and not raw.startswith("#"):
                    in_services = False
                if in_services and (m := _COMPOSE_SERVICE.match(raw)):
                    services.append(
                        {"name": m.group(1), "kind": "container", "path": path, "line": idx + 1}
                    )

        elif name == "dockerfile":
            services.append({"name": path, "kind": "dockerfile", "path": path, "line": 1})

        # Collect environment variable keys (never values!)
        if name in {".env.example", ".env.sample"}:
            for idx, raw in enumerate(text.splitlines()[:150]):
                if m := _ENV_EXAMPLE.match(raw):
                    env_vars.setdefault(
                        m.group(1), {"name": m.group(1), "path": path, "line": idx + 1}
                    )
        elif lang == "python" and len(text) <= 120_000:
            for m in _ENV_PY.finditer(text):
                key = m.group(1)
                if key not in env_vars and len(env_vars) < 40:
                    env_vars[key] = {
                        "name": key,
                        "path": path,
                        "line": text.count("\n", 0, m.start()) + 1,
                    }
        elif lang in {"javascript", "typescript", "jsx", "tsx"} and len(text) <= 120_000:
            for m in _ENV_JS.finditer(text):
                key = m.group(1)
                if key not in env_vars and len(env_vars) < 40:
                    env_vars[key] = {
                        "name": key,
                        "path": path,
                        "line": text.count("\n", 0, m.start()) + 1,
                    }

    return {
        "scripts": scripts[:24],
        "services": services[:16],
        "env_vars": sorted(env_vars.values(), key=lambda x: x["name"])[:30],
        "test_suites": test_suites,
        "ci_workflows": ci_workflows[:8],
    }
