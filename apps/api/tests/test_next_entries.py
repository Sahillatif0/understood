from uuid import UUID

from app.intelligence.next_entries import next_app_roots, next_entries

VERSION = UUID(int=1)
ROOTS = next_app_roots("workspace/package.json", '{"dependencies":{"next":"16"}}')


def test_next_page_uses_documented_heading_and_group_is_not_a_path_segment():
    [entry] = next_entries(
        VERSION,
        "workspace/src/app/(account)/members/[id]/page.tsx",
        "export default function Member() { return <h1>Member profile</h1> }",
        ROOTS,
    )
    assert entry["surface"] == "screen"
    assert entry["navigation"]["route"] == "/members/[id]"
    assert entry["navigation"]["label"] == "Member profile"
    assert entry["navigation"]["component"] == "Member"


def test_next_route_only_reports_exported_handlers_under_a_next_application():
    source = """
    function GET() {}
    export async function POST() {}
    export const PATCH = async () => {};
    export const OPTIONS = 'declared but not callable';
    """
    path = "workspace/app/api/notes/route.ts"
    result = next_entries(VERSION, path, source, ROOTS)
    assert [(item["label"], item["line"]) for item in result] == [
        ("POST /api/notes", 3),
        ("PATCH /api/notes", 4),
    ]
    assert next_entries(VERSION, "another/app/api/notes/route.ts", source, ROOTS) == []
    assert next_entries(VERSION, path, source, ()) == []
    assert next_entries(VERSION, "workspace/app/@slot/route.ts", source, ROOTS) == []
