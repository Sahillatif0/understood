from app.experience.visual_decisions import examples_in_python


def test_missing_or_found_lookup_uses_exact_lines():
    source = """
def get_record(key):
    result = lookup(key)
    if result is None:
        raise fail(404, "missing", "The record was not found.")
    return result
"""
    [example] = examples_in_python("records.py", source)
    wrong, right = example["cases"]
    assert wrong["choice"] == "No result is available"
    assert wrong["explanation"] == "The record was not found."
    assert wrong["source"]["line"] == 4
    assert right["outcome"] == "Gives the result back"
    assert right["source"]["line"] == 6


def test_list_check_does_not_claim_later_success():
    source = """
def validate(items):
    withheld = [item for item in items if item.status == "HOLD"]
    if withheld:
        raise Rejected(message="Some items are on hold.")
    confirm(items)
"""
    [example] = examples_in_python("checks.py", source)
    assert example["object"] == "What are we starting with?"
    assert example["condition"] == 'item.status == "HOLD"'
    assert example["cases"][0]["choice"] == "At least one is marked “Hold”"
    assert example["cases"][1]["outcome"] == "Moves to the next step"


def test_no_visual_for_unsupported_or_incomplete_behavior():
    for source in (
        "def broken(:",
        "def check(x):\n    if not x:\n        raise ValueError('Missing.')\n",
        "def check(x):\n    if x:\n        raise ValueError('Missing.')\n"
        "    else:\n        return x\n",
        "def check(x):\n    if x:\n        raise ValueError(diagnostic())\n    return x\n",
        "def check(x):\n    if x:\n        return x\n    return None\n",
    ):
        assert examples_in_python("ambiguous.py", source) == []


def test_plain_status_labels_are_not_guessed_for_arbitrary_predicates():
    source = """
def validate(items):
    matches = [item for item in items if should_reject(item)]
    if matches:
        raise Rejected(message="Some items must be reviewed.")
    review(items)
"""
    [example] = examples_in_python("checks.py", source)
    assert example["condition"] == "should_reject(item)"
    assert example["cases"][0]["choice"] == "At least one item matches"
    assert example["cases"][1]["choice"] == "No items match"


def test_adjacent_checkpoints_link_without_skipping_an_unknown_branch():
    source = """
def send(details, photos, case):
    if details is None:
        raise ValueError("Details are required.")
    photos_to_redo = [photo for photo in photos if photo.status == "NEEDS_RETAKE"]
    if photos_to_redo:
        raise ValueError("Use a different photo.")
    old_status = case.status
    case.status = States.SUBMITTED.value
    return case
"""
    first, second = examples_in_python("workflow.py", source)
    assert first["journey"] == second["journey"]
    assert first["journey"]["steps"] == [first["id"], second["id"]]
    assert first["journey"]["end"]["title"] == "Next status: Submitted"
    assert first["journey"]["end"]["source"]["line"] == 9
    assert (
        "journey"
        not in examples_in_python(
            "workflow.py",
            source.replace("    old_status", "    await_external_check()\n    old_status").replace(
                "    photos_to_redo =",
                "    if extra_guard():\n        return case\n    photos_to_redo =",
            ),
        )[0]
    )


def test_single_guard_and_return_form_a_complete_local_example():
    snippet = """
def lookup_record(result):
    if result is None:
        raise ValueError("Record missing.")
    return result
"""
    [example] = examples_in_python("lookup.py", snippet)
    assert example["journey"]["end"]["title"] == "Gives the result back"
    assert example["journey"]["steps"] == [example["id"]]
