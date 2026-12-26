"""Desktop selection runs in a separate GUI process, outside ASGI worker threads."""

import subprocess
import sys
from pathlib import Path
from threading import Lock

from app.ingestion.models import IngestionError

_dialog = Lock()
_SCRIPT = """
import sys
from tkinter import Tk, filedialog

window = Tk()
window.withdraw()
window.attributes("-topmost", True)
folder = filedialog.askdirectory(parent=window, mustexist=True,
    title="Understood — Select a trusted project to preview")
window.destroy()
sys.stdout.buffer.write(folder.encode("utf-8"))
"""


def choose_folder() -> Path | None:
    if not _dialog.acquire(blocking=False):
        raise IngestionError("A folder picker is already open.")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", _SCRIPT],
            capture_output=True,
            timeout=60,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if not result.stdout:
            return None
        root = Path(result.stdout.decode("utf-8")).resolve(strict=True)
        if not root.is_dir() or not root.name or root == Path.home():
            raise IngestionError("Choose a project folder instead of a drive or home folder.")
        return root
    except subprocess.TimeoutExpired as exc:
        raise IngestionError("Folder selection timed out. Browse again.") from exc
    except (OSError, subprocess.CalledProcessError, UnicodeError) as exc:
        raise IngestionError(
            "The picker needs a local desktop and Python Tk. You can also configure "
            "UNDERSTOOD_LOCAL_REPOSITORY_ROOTS and restart Understood."
        ) from exc
    finally:
        _dialog.release()
