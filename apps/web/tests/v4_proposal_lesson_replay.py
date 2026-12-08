"""Serve the recorded MyPortfolio proposals and explicitly mocked scoped teaching."""

import json
from copy import deepcopy
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from app.experience import routes as experience_routes
from app.intelligence import providers
from app.intelligence.providers import ProviderUnavailable
from app.learning import grounded
from app.retrieval import proposal_lessons, routes
from v4_real_world import main

RECORDS = Path("test-results/v4/real-world/integrated-live")
OUT = Path("test-results/v4/real-world/proposal-lessons")


def capture(kind, payload):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "mock-calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps({"kind": kind, "payload": payload}, ensure_ascii=False) + "\n")


class Replay:
    def generate_json_schema(self, _, payload, _schema, **_options):
        capture("recorded-proposals", payload)
        frozen = json.loads((RECORDS / "capture-1.json").read_text("utf-8"))
        original = json.loads(frozen["body"]["input"][0]["content"])
        current = {
            (row["path"], row["content"]): row["id"] for row in payload["evidence"]
        }
        mapping = {
            row["id"]: current[(row["path"], row["content"])]
            for row in original["evidence"]
        }
        names = {
            (row["name"], tuple(sorted(row["evidence_ids"]))): row["id"]
            for row in payload["symbols"]
        }
        symbols = {
            row["id"]: names.get((
                row["name"], tuple(sorted(mapping[ref] for ref in row["evidence_ids"]))
            ))
            for row in original["symbols"]
        }
        answer = deepcopy(json.loads((RECORDS / "raw-1.json").read_text("utf-8")))
        answer["purpose_evidence_ids"] = [mapping[ref] for ref in answer["purpose_evidence_ids"]]
        for row in answer["proposals"]:
            row["evidence_ids"] = [mapping[ref] for ref in row["evidence_ids"]]
            row["symbol_ids"] = [symbols[ref] for ref in row["symbol_ids"]]
            assert None not in row["symbol_ids"]
        return answer

    def generate_structured(self, _, payload):
        capture("mock-teaching", payload)
        if "Follow featured project links" in payload["question"]:
            raise ProviderUnavailable(
                "Mock private provider message",
                diagnostics={"http_status": 200, "termination": "error", "event_count": 1},
            )
        assert "Explore projects" in payload["question"]
        render = next(item for item in payload["evidence"] if "PROJECTS.map" in item["text"])
        collection = next(item for item in payload["evidence"] if "const PROJECTS" in item["text"])
        assert render["start_line"] == 28
        assert (collection["start_line"], collection["end_line"]) == (1, 26)
        return {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "The project names, descriptions and tools come from the PROJECTS array in this file.",
                    "simple": "The website keeps a list of work to put on display.",
                    "citation_ids": [collection["id"]],
                },
                {
                    "text": "ProjectIndex renders a row for each project. It only renders a link for entries with an href.",
                    "simple": "Each project gets a row. A row gets an open link only if the list includes an address for it.",
                    "citation_ids": [render["id"]],
                },
            ],
            "limitation": "The source does not establish whether a destination is currently online.",
            "teaching": [
                {
                    "kind": "analogy",
                    "illustrative_text": "Think of an exhibition with one label per item. Only some labels include a door to see more.",
                    "claim_indices": [0, 1],
                },
                {"kind": "decision", "claim_indices": [0, 1]},
            ],
        }


if __name__ == "__main__":
    original = experience_routes.project_proposals

    def proposals(db, version_id, artifact, *, request=False):
        grounded.get_session_factory = lambda: sessionmaker(db.get_bind())
        return original(db, version_id, artifact, request=request)

    experience_routes.project_proposals = proposals
    grounded.configured_v3_generator = Replay
    proposal_lessons.configured_v3_generator = Replay
    routes.configured_v3_generator = lambda: None
    routes.configured_embedder = lambda: None
    providers.configured_embedder = lambda: None
    main()
