"""Measure local retrieval on an indexed python-humanize/humanize snapshot."""

from argparse import ArgumentParser
from time import perf_counter
from uuid import UUID

from app.core.database import get_session_factory
from app.retrieval.search import search

# Require the implementation symbol and path, not a mention in a test or README.
CASES = [
    ("filesize", "naturalsize", "How does naturalsize handle binary units?"),
    ("filesize", "naturalsize", "Why do 1000 bytes become 1.0 kB?"),
    ("number", "ordinal", "How does ordinal choose a suffix?"),
    ("number", "ordinal", "How is a number turned into 1st or 2nd?"),
    ("number", "intcomma", "Where are commas added to large integers?"),
    ("number", "intword", "How do I format a million as words?"),
    ("number", "fractional", "How are decimals converted to fractions?"),
    ("number", "scientific", "How do I display scientific notation?"),
    ("lists", "natural_list", "How does natural_list join items?"),
    ("time", "naturaltime", "Where is the phrase seconds ago produced?"),
    ("time", "naturalday", "What returns yesterday or tomorrow?"),
    ("time", "precisedelta", "How does precisedelta suppress units?"),
    ("i18n", "activate", "Where do I activate a locale?"),
    ("i18n", "get_translation", "How does get_translation work?"),
    ("i18n", "decimal_separator", "Where is the decimal separator selected?"),
]


def evaluate(version_id: UUID) -> None:
    with get_session_factory()() as db:
        for mode in ("keyword", "graph"):
            started = perf_counter()
            ranks = []
            for module, symbol, query in CASES:
                results = search(db, version_id, query, mode=mode, limit=5).results
                rank = next(
                    (
                        i
                        for i, item in enumerate(results, 1)
                        if item.path == f"src/humanize/{module}.py"
                        and item.symbol == symbol
                    ),
                    None,
                )
                if rank is None:
                    print(f"{mode} missed {symbol}: {query}")
                ranks.append(rank)
            elapsed = 1000 * (perf_counter() - started) / len(ranks)
            print(
                f"{mode}: top1={ranks.count(1)}/{len(ranks)} "
                f"top5={sum(map(bool, ranks))}/{len(ranks)} mean={elapsed:.2f} ms"
            )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("version_id", type=UUID)
    evaluate(parser.parse_args().version_id)
