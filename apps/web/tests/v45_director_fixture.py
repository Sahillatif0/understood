"""Explicitly offline provider doubles for the indexed Lantern Library browser task."""

import base64
import json
import struct
import zlib
from types import SimpleNamespace

import httpx


def _image_fixture():
    width = 1024
    paper = bytes((244, 232, 202))
    rows = [bytearray(paper * width) for _ in range(width)]

    def panel(x, y, w, h, rgb):
        for row in rows[y:y + h]:
            row[x * 3:(x + w) * 3] = bytes(rgb) * w

    ink = (51, 65, 50)
    panel(212, 283, 600, 438, ink)
    panel(224, 295, 576, 414, (220, 189, 145))
    panel(224, 497, 576, 13, ink)
    for x, y, height, cloth in (
        (273, 341, 156, (161, 89, 59)), (388, 322, 175, (82, 111, 83)),
        (506, 363, 134, (192, 132, 44)), (624, 339, 158, (95, 119, 122)),
    ):
        panel(x, y, 75, height, ink)
        panel(x + 7, y + 7, 61, height - 12, cloth)
        panel(x + 12, y + 31, 51, 9, (232, 214, 175))
    panel(395, 560, 225, 84, ink)
    panel(404, 569, 207, 66, paper)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return base64.b64encode(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + row for row in rows)))
        + chunk(b"IEND", b"")
    ).decode()


class LanternDirector:
    model = "offline-lantern-director"

    def generate_structured(self, instructions, request):
        if "story is" not in instructions:
            raise AssertionError("Expected production director prompt.")
        evidence = request["evidence"]
        route_ref = next(part["id"] for part in evidence if "const shelf = findShelf" in part["text"])
        lookup = next(part["id"] for part in evidence if "Object.hasOwn" in part["text"])
        return {
            "insufficient_evidence": False,
            "claims": [
                {
                    "text": "The route passes the requested name to findShelf.",
                    "simple": "Someone asks for a named shelf.",
                    "citation_ids": [route_ref], "support": "direct",
                },
                {
                    "text": "findShelf returns a list only for an own key of the shelves object.",
                    "simple": "The catalog looks for that shelf name on its own list.",
                    "citation_ids": [lookup], "support": "direct",
                },
                {
                    "text": "showShelf returns HTTP 404 with an error object for an unknown shelf.",
                    "simple": "An unfamiliar shelf name gets a message that it cannot be found.",
                    "citation_ids": [route_ref], "support": "direct",
                },
                {
                    "text": "showShelf returns the matching shelf as the books field of the response.",
                    "simple": "A known shelf gets its list of books back.",
                    "citation_ids": [route_ref], "support": "direct",
                },
            ],
            "limitation": "The indexed server does not establish how any reader sees the response.",
            "teaching": [{
                "kind": "analogy", "claim_indices": [0, 1, 2, 3],
                "illustrative_text": "A desk attendant takes a shelf name and checks a card catalog.",
            }],
            "visual": {
                "story": {
                    "title": "From shelf name to reading list",
                    "introduction": "Ask for a shelf by name. A known name gets a list of books.",
                    "nodes": [
                        {"id": "visitor", "label": "Ask for a shelf", "object": "message", "claim": 0},
                        {"id": "catalog", "label": "Check the catalog", "object": "decision", "claim": 1},
                        {"id": "unknown", "label": "Shelf missing", "object": "source", "claim": 2},
                        {"id": "listed", "label": "Send the book list", "object": "collection", "claim": 3},
                    ],
                    "links": [
                        {"origin": "visitor", "target": "catalog", "label": "Look up the name", "claim": 0},
                        {"origin": "catalog", "target": "unknown", "label": "No match", "claim": 2},
                        {"origin": "catalog", "target": "listed", "label": "Name found", "claim": 3},
                    ],
                },
                "experiment": {
                    "title": "Add up books from two sample shelves",
                    "operation": "total", "control": "Include samples", "initial": 0,
                    "samples": [{"label": "Moon", "value": 2}, {"label": "Shore", "value": 4}],
                },
                "illustration": {
                    "subject": "A hand-lettered card catalog", "metaphor": "A library reading room.",
                    "objects": ["A shelf", "Books", "A catalog drawer"],
                    "composition": "A shelf with a small catalog drawer below.",
                    "purpose": "Give shelf names a familiar physical meaning.",
                    "alt": "Books above a drawer on a wooden shelf.",
                },
            },
        }


def enable(factory, permitted_repository):
    from app.intelligence import providers
    from app.repositories.models import Repository
    from app.retrieval import routes, teaching_images

    image = _image_fixture()

    def fake_image(request):
        assert str(request.url) == teaching_images.IMAGE_URL
        brief = json.loads(request.content)["prompt"]
        assert brief.startswith(teaching_images.STYLE)
        if "storm" in brief:
            return httpx.Response(503, json={"error": "mock failure"})
        return httpx.Response(200, json={"data": [{"b64_json": image}]})

    def permission(repository_id):
        from uuid import UUID

        if UUID(repository_id) != permitted_repository:
            return False
        with factory() as db:
            repo = db.get(Repository, permitted_repository)
            return repo is not None and repo.allow_remote_source

    routes.configured_v3_generator = LanternDirector
    providers._repository_remote_permission = permission
    teaching_images.provider_settings = lambda: SimpleNamespace(allow_source_sharing=True)
    settings = teaching_images.ImageSettings(
        allow_image_generation=True, image_api_key="offline-fixture-only",
    )
    teaching_images.ImageSettings = lambda: settings
    real_transport = teaching_images.generate_image
    teaching_images.generate_image = lambda config, brief: real_transport(
        config, brief, transport=httpx.MockTransport(fake_image)
    )
