"""Run the pinned V4 evaluation with recorded answers and offline teaching fixtures only."""

import json
from copy import deepcopy
from pathlib import Path

from app.experience import routes as experience_routes
from app.learning import grounded
from app.retrieval import routes as retrieval_routes
from sqlalchemy.orm import sessionmaker
from v4_real_world import main

RECORDS = Path("test-results/v4/real-world/live-pilot")


class Replay:
    def generate_structured(self, _prompt, payload):
        for case in range(1, 7):
            pack = json.loads(
                (RECORDS / f"capture-{case}.json").read_text(encoding="utf-8")
            )
            original = json.loads(pack["body"]["input"][0]["content"])
            if original["question"] == payload["question"]:
                break
        else:
            raise AssertionError("Replay accepts only the frozen questions.")
        current = {
            (item["path"], item["start_line"], item["end_line"], item["text"]): item[
                "id"
            ]
            for item in payload["evidence"]
        }
        remap = {
            item["id"]: current.get(
                (item["path"], item["start_line"], item["end_line"], item["text"])
            )
            for item in original["evidence"]
        }
        raw = json.loads((RECORDS / f"raw-{case}.json").read_text(encoding="utf-8"))
        for claim in raw["claims"]:
            claim["citation_ids"] = [
                remap[citation] for citation in claim["citation_ids"]
            ]
            assert None not in claim["citation_ids"], "Replay citation changed"
        if case == 1:
            return raw
        # This optional block selection is mocked; the underlying claims are the recorded live output.
        if case in {2, 3, 4}:
            raw = deepcopy(raw)
            raw["teaching"] = [{"kind": "story", "claim_indices": [0, 1, 2]}]
            if case == 2:
                raw["teaching"].append({"kind": "decision", "claim_indices": [3, 4, 5]})
                raw["claims"][0]["simple"] = (
                    "You fill out the inquiry. The site sends it for checking."
                )
            elif case == 3:
                raw["teaching"].append(
                    {
                        "kind": "analogy",
                        "claim_indices": [0, 1, 2],
                        "illustrative_text": "A library gives a receipt before its staff catalogue the books.",
                    }
                )
                raw["teaching"].append({"kind": "experiment", "scene": "queue"})
            else:
                raw["teaching"].append(
                    {"kind": "annotated_source", "claim_indices": [3, 4]}
                )
        return raw

    def generate_json_schema(self, _prompt, payload, _schema, **_options):
        selected = next(
            item
            for item in payload["evidence"]
            if item["path"] == "src/components/ProjectIndex.tsx"
            and "PROJECTS.map" in item["content"]
            and "{href &&" in item["content"]
        )
        symbol = next(
            item
            for item in payload["symbols"]
            if selected["id"] in item["evidence_ids"]
        )
        return {
            "purpose": "Visitors can browse selected engineering work and open project links.",
            "purpose_evidence_ids": [selected["id"]],
            "proposals": [
                {
                    "name": "Browse project work",
                    "workflow": "The project index builds entries and shows a link when a URL is provided.",
                    "teaching_subject": "how the project list decides which links to display",
                    "limitation": "The excerpt cannot establish whether an external link works.",
                    "evidence_ids": [selected["id"]],
                    "symbol_ids": [symbol["id"]],
                }
            ],
        }


def serve():
    retrieval_routes.configured_v3_generator = Replay
    original = experience_routes.project_proposals

    def proposals(db, version_id, artifact, *, request=False):
        grounded.get_session_factory = lambda: sessionmaker(db.get_bind())
        grounded.configured_v3_generator = Replay
        return original(db, version_id, artifact, request=request)

    experience_routes.project_proposals = proposals
    main()


if __name__ == "__main__":
    serve()
