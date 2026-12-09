from app.intelligence.documented_journey import documented_journey


def test_recovers_an_explicit_user_workflow_with_exact_source_line():
    raw = "  - Customer submits an order → Store checks stock → Customer gets a receipt."
    document = f"# Shop\n\n## Customer workflow\n{raw}\n"
    flow = documented_journey("README.md", document)
    assert flow == {
        "steps": [
            "Customer submits an order",
            "Store checks stock",
            "Customer gets a receipt",
        ],
        "evidence": {"path": "README.md", "start": 4, "end": 4, "excerpt": raw},
    }


def test_prefers_the_documented_end_to_end_path_over_a_shorter_one():
    text = """# An order tracker

## User journeys

- See an order → filter by date → open the receipt.
- Place an order → validate the items → record payment → send a receipt.
"""
    flow = documented_journey("README.md", text)
    assert flow and flow["steps"][0] == "Place an order"


def test_does_not_turn_setup_code_or_unlabeled_arrows_into_a_user_workflow():
    document = """# Example

- Click here → do something → finish.

## Install workflow

- Install Runtime → Run Setup → Start server.

## Customer workflow

```text
- Alice clicks a button → app emits an event → app shows a receipt.
```
> - Read this example → note the caveat → do not infer behavior.
"""
    assert documented_journey("README.md", document) is None
