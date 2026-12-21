from collections import Counter
from hashlib import sha256

from app.architecture.indexing import Node, Projection
from app.ingestion.models import Language, Snapshot, SourceFile
from app.learning.indexing import (
    MAX_EVIDENCE_PER_CONCEPT,
    Evidence,
    _ranked_evidence,
    evidence_priority,
    extract_concepts,
)


def _source(path: str, text: str) -> SourceFile:
    return SourceFile(path, Language.PYTHON, text, sha256(text.encode()).hexdigest())


def _many_try_blocks(count: int) -> str:
    blocks = [
        f"def handle_{i}():\n    try:\n        return {i}\n"
        f"    except ValueError:\n        return 0\n"
        for i in range(count)
    ]
    return "\n".join(blocks)


def _async_file(path: str, await_count: int) -> tuple[SourceFile, tuple[Node, ...]]:
    awaits = "\n".join(f"    await step_{i}()" for i in range(await_count))
    text = f"async def run():\n{awaits}\n"
    node = Node(
        id=f"fn:{path}:run",
        kind="function",
        label="run",
        path=path,
        start_line=1,
        end_line=1 + await_count,
        signature="async def run()",
    )
    return _source(path, text), (node,)


def test_first_alphabetic_file_does_not_crowd_out_other_product_files() -> None:
    heavy = _source("a_heavy.py", _many_try_blocks(30))
    others = [
        _source(f"src/module_{i:02d}.py", _many_try_blocks(1))
        for i in range(1, MAX_EVIDENCE_PER_CONCEPT)
    ]
    snapshot = Snapshot("local:diversity", "diversity", "main", "a" * 40, (heavy, *others))

    result = extract_concepts(snapshot, Projection(nodes=(), edges=()))
    exceptions = [item for item in result if item.concept_id == "exceptions"]

    assert len(exceptions) == MAX_EVIDENCE_PER_CONCEPT
    paths = [item.path for item in exceptions]
    assert len(set(paths)) == MAX_EVIDENCE_PER_CONCEPT
    assert paths[0] == "a_heavy.py"
    assert set(paths[1:]) == {f"src/module_{i:02d}.py" for i in range(1, MAX_EVIDENCE_PER_CONCEPT)}


def test_round_robin_balances_examples_across_product_files() -> None:
    files = tuple(_source(f"app/mod_{name}.py", _many_try_blocks(10)) for name in "abcde")
    snapshot = Snapshot("local:balanced", "balanced", "main", "b" * 40, files)

    result = extract_concepts(snapshot, Projection(nodes=(), edges=()))
    exceptions = [item for item in result if item.concept_id == "exceptions"]

    assert len(exceptions) == MAX_EVIDENCE_PER_CONCEPT
    counts = Counter(item.path for item in exceptions)
    assert counts == {
        "app/mod_a.py": 5,
        "app/mod_b.py": 5,
        "app/mod_c.py": 5,
        "app/mod_d.py": 5,
        "app/mod_e.py": 4,
    }
    # First round contains one representative occurrence from each file.
    assert [item.path for item in exceptions[:5]] == [f"app/mod_{name}.py" for name in "abcde"]


def test_prefers_direct_and_symbol_linked_evidence_within_file() -> None:
    items = [
        Evidence("async", "app/worker.py", 1, 1, "inferred", confidence="inferred"),
        Evidence("async", "app/worker.py", 2, 2, "bare await", confidence="direct", symbol_id=None),
        Evidence(
            "async",
            "app/worker.py",
            10,
            10,
            "async function",
            confidence="direct",
            symbol_id="fn:worker:run",
        ),
    ]

    ranked = _ranked_evidence(items)

    assert [item.start_line for item in ranked] == [10, 2, 1]


def test_async_declaration_with_symbol_leads_each_file_over_bare_awaits() -> None:
    file_a, nodes_a = _async_file("app/a_worker.py", 15)
    file_b, nodes_b = _async_file("app/b_worker.py", 15)
    snapshot = Snapshot("local:async-rank", "async-rank", "main", "c" * 40, (file_a, file_b))
    projection = Projection(nodes=(*nodes_a, *nodes_b), edges=())

    result = extract_concepts(snapshot, projection)
    async_items = [item for item in result if item.concept_id == "async"]

    assert len(async_items) == MAX_EVIDENCE_PER_CONCEPT
    assert [item.path for item in async_items[:2]] == ["app/a_worker.py", "app/b_worker.py"]
    assert all(item.symbol_id is not None for item in async_items[:2])


def test_product_code_tier_still_beats_repeated_secondary_paths() -> None:
    product_files = (
        _source("z_app/service.py", _many_try_blocks(10)),
        _source("z_app/worker.py", _many_try_blocks(10)),
    )
    secondary_files = (
        _source("alembic/versions/0001_init.py", _many_try_blocks(10)),
        _source("app/Generated/client.py", _many_try_blocks(10)),
        _source("app/Migrations/0002_next.py", _many_try_blocks(10)),
        _source("app/Tests/test_service.py", _many_try_blocks(10)),
        _source("app\\test\\helper.py", _many_try_blocks(10)),
    )
    snapshot = Snapshot(
        "local:tiers", "tiers", "main", "d" * 40, (*secondary_files, *product_files)
    )

    result = extract_concepts(snapshot, Projection(nodes=(), edges=()))
    exceptions = [item for item in result if item.concept_id == "exceptions"]

    assert len(exceptions) == MAX_EVIDENCE_PER_CONCEPT
    product_paths = {"z_app/service.py", "z_app/worker.py"}
    assert {item.path for item in exceptions[:20]} == product_paths
    # Remaining 4 slots pick 1 representative from 4 distinct secondary files.
    secondary_selected = exceptions[20:]
    assert len(secondary_selected) == 4
    assert len({item.path for item in secondary_selected}) == 4
    assert not ({item.path for item in secondary_selected} & product_paths)


def test_extract_concepts_is_deterministic_and_independent_of_file_order() -> None:
    files = (
        _source("a_heavy.py", _many_try_blocks(28)),
        _source("b_api.py", _many_try_blocks(4)),
        _source("c_core.py", _many_try_blocks(6)),
        _source("tests/test_heavy.py", _many_try_blocks(10)),
        _source("alembic/versions/0001.py", _many_try_blocks(10)),
    )
    forward = Snapshot("local:order", "order", "main", "e" * 40, files)
    backward = Snapshot("local:order", "order", "main", "e" * 40, tuple(reversed(files)))

    first = extract_concepts(forward, Projection(nodes=(), edges=()))
    second = extract_concepts(forward, Projection(nodes=(), edges=()))
    reversed_result = extract_concepts(backward, Projection(nodes=(), edges=()))

    assert first == second
    assert first == reversed_result


def test_evidence_priority_backwards_compatibility() -> None:
    app_a = Evidence("exceptions", "app/a.py", 1, 1, "app")
    app_z = Evidence("exceptions", "z_app/b.py", 1, 1, "app")
    sec_win = Evidence("exceptions", "app\\Tests\\t.py", 1, 1, "tests")
    sec_mig = Evidence("exceptions", "migrations/0001.py", 1, 1, "migrations")

    ranked = sorted([sec_mig, sec_win, app_z, app_a], key=evidence_priority)
    assert [item.path for item in ranked] == [
        "app/a.py",
        "z_app/b.py",
        "app\\Tests\\t.py",
        "migrations/0001.py",
    ]
