"""Optional, CPU-only Ask model. Run as a script to install the pinned Windows files."""

import hashlib
import os
import platform
import shutil
import sys
from functools import lru_cache
from pathlib import Path
from urllib.request import urlopen

DIRECTORY = Path(__file__).resolve().parents[4] / "artifacts" / "local-ai"
MODEL = DIRECTORY / "qwen.gguf"
RUNTIME = DIRECTORY / "runtime.zip"
MODEL_NAME = "Qwen2.5-Coder-1.5B-Instruct-Q4_K_M"
FILES = {
    MODEL: (
        "https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/"
        "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf",
        "cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046",
    ),
    RUNTIME: (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13721/"
        "llama-b13721-bin-win-cpu-x64.zip",
        "70a96c31253011ed1950834ecb530e59a69054539a57d09ac87f83ca1ceea9a4",
    ),
}


def supported() -> bool:
    return sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64")


def installed() -> bool:
    return supported() and all(path.is_file() for path in FILES)


@lru_cache(maxsize=4)
def _digest(path: Path, size: int, modified: int) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(path: Path, expected: str) -> bool:
    info = path.stat()
    return _digest(path, info.st_size, info.st_mtime_ns) == expected


def install() -> None:
    if not supported():
        raise SystemExit("The bundled CPU runtime requires Windows x64.")
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for path, (url, expected) in FILES.items():
        if path.is_file() and verified(path, expected):
            continue
        print(f"Downloading {path.name} ...", flush=True)
        temporary = path.with_suffix(".part")
        with urlopen(url, timeout=120) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if not verified(temporary, expected):
            raise SystemExit(f"Checksum mismatch for {path.name}. Installation stopped.")
        os.replace(temporary, path)
    print("Free AI is ready. Refresh Ask to use it.")


if __name__ == "__main__":
    install()
