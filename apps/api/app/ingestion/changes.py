"""Deterministic comparison of captured source and indexed symbols."""

from dataclasses import dataclass
from hashlib import sha256

from app.ingestion.models import WorkingTreeSnapshot
from app.parsing.contracts import FileAnalysis


@dataclass(frozen=True, slots=True)
class WorktreeChanges:
    added_files: tuple[str, ...]
    modified_files: tuple[str, ...]
    removed_files: tuple[str, ...]
    added_symbols: tuple[tuple[str, str], ...]
    modified_symbols: tuple[tuple[str, str], ...]
    removed_symbols: tuple[tuple[str, str], ...]


def compare_worktrees(
    before: WorkingTreeSnapshot,
    after: WorkingTreeSnapshot,
    before_analyses: dict[str, FileAnalysis],
    after_analyses: dict[str, FileAnalysis],
) -> WorktreeChanges:
    """Compare captured files and symbol bodies without attributing changes to Git commits."""
    old = {item.path: item for item in before.files}
    new = {item.path: item for item in after.files}
    for files, analyses in ((old, before_analyses), (new, after_analyses)):
        if any(
            path not in analyses or analyses[path].content_hash != item.content_hash
            for path, item in files.items()
        ):
            raise ValueError("Analysis does not match captured source.")

    def symbols(files, analyses):
        result = {}
        for path, source in files.items():
            lines = source.text.splitlines()
            for symbol in analyses[path].symbols:
                body = "\n".join(lines[symbol.span.start_line - 1 : symbol.span.end_line])
                result[path, symbol.qualified_name] = sha256(body.encode()).hexdigest()
        return result

    old_symbols = symbols(old, before_analyses)
    new_symbols = symbols(new, after_analyses)
    return WorktreeChanges(
        added_files=tuple(sorted(new.keys() - old.keys())),
        modified_files=tuple(
            sorted(
                path
                for path in new.keys() & old.keys()
                if new[path].content_hash != old[path].content_hash
            )
        ),
        removed_files=tuple(sorted(old.keys() - new.keys())),
        added_symbols=tuple(sorted(new_symbols.keys() - old_symbols.keys())),
        modified_symbols=tuple(
            sorted(
                key
                for key in new_symbols.keys() & old_symbols.keys()
                if new_symbols[key] != old_symbols[key]
            )
        ),
        removed_symbols=tuple(sorted(old_symbols.keys() - new_symbols.keys())),
    )
