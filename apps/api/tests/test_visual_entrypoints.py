from app.experience.visual_entrypoints import (
    displayed_response_ids,
    matched_path,
    path_shape,
    preparation_steps,
    python_routes,
    role_dependencies,
    screen_calls,
    screen_routes,
    string_previews,
    terminal_preview,
    tracking_assertions,
)


def test_match_requires_same_method_checked_by_join_and_same_static_segments():
    source = """
router = APIRouter(prefix="/orders")
@router.post("/{id}/confirm")
def confirm():
    pass
"""
    method, route = python_routes(source)[4]
    assert method == "post"
    assert matched_path(route, path_shape("/orders/${id}/confirm", server=False))
    assert not matched_path(route, path_shape("/refunds/${id}/confirm", server=False))
    assert not matched_path(route, path_shape("/orders/${id}/close", server=False))
    assert path_shape("/orders/${buildId()}/confirm", server=False) is None
    assert path_shape("/orders/${id}/confirm?dry=true", server=False) is None


def test_screen_join_and_test_reference_are_not_project_specific():
    screen = """
async function postOrder() {
    const result = await api.post<Order>(`/orders/${id}/confirm`, {});
    setReference(result.code);
}
const view = <button onClick={() => void postOrder()} data-testid="confirm">Confirm</button>;
const [reference, setReference] = useState("");
const confirmation = <p data-testid="ref">{reference}</p>;
"""
    assert list(screen_calls(screen)) == [("post", ("orders", ":", "confirm"), 6, 3, "confirm")]
    test = """
await page.locator('[data-testid="confirm"]').click();
const ref = page.locator('[data-testid="ref"]');
const code = (await ref.textContent())?.trim();
await page.getByRole('button', { name: /my orders/i }).click();
await expect(page.getByText(code).first()).toBeVisible();
"""
    assert tracking_assertions(test, "confirm", displayed_response_ids(screen, 3)) == [
        ("My Orders", 4, 5)
    ]
    assert not tracking_assertions(
        test.replace("getByText(code)", "getByText(other)"),
        "confirm",
        displayed_response_ids(screen, 3),
    )
    assert not tracking_assertions(test, "confirm", displayed_response_ids(screen, 4))


def test_roles_require_an_explicit_dependency():
    source = """
Customer = Annotated[Actor, Depends(require_roles(Role.BUYER, Role.HELPER))]
def order(actor: Customer):
    pass
def unknown(actor: Anonymous):
    pass
"""
    assert role_dependencies(source) == {3: (["Buyer", "Helper"], 2)}
    assert not role_dependencies(source.replace("Role.BUYER", "runtime_roles()"))


def test_preparation_terminal_and_string_previews_require_literal_source():
    test = """
test("scenario", async ({ page }) => {
    await page.goto('/items/new');
    await fillForm(page);
    await expect(page.locator('[data-testid="wizard"]')).toHaveAttribute('data-step', 'review');
    await page.locator('[data-testid="confirm"]').click();
});
"""
    assert [item["title"] for item in preparation_steps(test, "confirm")] == [
        "Open the starting screen",
        "Fill form",
        "Review",
    ]
    assert preparation_steps(test.replace("'/items/new'", "computePath()"), "confirm") == []
    cli_source = """
def main():
    parser = argparse.ArgumentParser(description="Inspect files")
    subs = parser.add_subparsers(dest="command")
    local = subs.add_parser("local")
    local.add_argument("path")
    local.add_argument("--verbose")
"""
    assert terminal_preview(cli_source)["commands"][0]["args"] == ["path", "--verbose"]
    assert terminal_preview(cli_source.replace('"local"', "get_name()")) is None
    assert string_previews("def clean(value):\n    return value.strip().lower()\n") == [
        {"name": "clean", "line": 2},
    ]
    assert not string_previews("def clean(value):\n    return transform(value)\n")


def test_screen_routes_distinguish_declared_roles_and_unknown_access():
    source = """
    import { Routes, Route } from 'react-router-dom';
    export const screens = (
      <Routes>
        <Route path="/tools" element={<ToolsPage />} />
        <Route path="/team"
          element={<RequireRole roles={['OWNER', 'REVIEWER']}><Layout /></RequireRole>}>
          <Route index element={<TeamHome />} />
          <Route path="audit"
            element={<RequireRole roles={['REVIEWER']}><AuditLog /></RequireRole>} />
          <Route path="hidden" element={<RequireRole roles={reserved}><Hidden /></RequireRole>} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    );
    """
    by_route = {x["route"]: x for x in screen_routes(source)}
    assert set(by_route) == {"/tools", "/team", "/team/audit"}
    assert by_route["/tools"]["roles"] == []
    assert by_route["/tools"]["title"] == "Tools"
    assert by_route["/team"]["roles"] == ["Owner", "Reviewer"]
    assert by_route["/team/audit"]["roles"] == ["Reviewer"]
    assert screen_routes(source.replace("react-router-dom", "other")) == []


def test_terminal_preview_reads_literal_options_from_partial_and_groups():
    source = """
import argparse
from functools import partial

def make_cli():
    factory = partial(argparse.ArgumentParser, description="Convert text")
    parser = factory()
    parser.add_argument('filename')
    options = parser.add_argument_group('output')
    options.add_argument('-o', '--output')
"""
    assert terminal_preview(source)["commands"][0]["args"] == ["filename", "-o / --output"]
    assert terminal_preview(source.replace("from functools", "from unrelated")) is None
