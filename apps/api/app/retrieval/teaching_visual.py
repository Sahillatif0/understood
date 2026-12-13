"""Bounded composition data for the existing teaching renderer."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Label = Annotated[str, Field(min_length=1, max_length=64)]
Sentence = Annotated[str, Field(min_length=1, max_length=280)]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,23}$")]
Quantity = Annotated[int, Field(strict=True, ge=0, le=100)]

DIRECTOR = (
    " Teach the learner's current question with the smallest useful composition. "
    "Use the learner's explicit preferences and requests without assuming mastery. "
    "Start with practical meaning, then name the implementation. If someone is confused, "
    "try a different concrete example. Share facts across depths. Answer with grounded claims "
    "even if no visual is useful. Optional story, experiment, or illustration must be nested "
    'inside the single top-level "visual" object, never alongside claims. '
    "Omit any visual part without educational value. "
    "visual.story is {title, introduction, nodes, links}. "
    "Keep the title, introduction, and labels short and put implementation assertions in claims. "
    "Nodes (1 to 6 in reading order) have "
    "{id,label,object,claim}: claim is a zero-based index of a cited non-unresolved claim; "
    "object is actor, message, record, collection, decision, storage, queue, worker, "
    "credential, system or source. Links (0 to 8) have {origin,target,label,claim}; "
    "cite a relationship only if the claim itself establishes it. Omit unknown links. "
    "Illustrative links or branches must not stand in for runtime evidence. "
    "An experiment is {title,control,operation,initial,samples}; use 2 to 5 named samples "
    "{label,value} with values 0 to 100 and initial 0 to 100. Operations are filter_min, "
    "sort, map_add, count, total. Experiments are illustrative. Give the control a concrete "
    "meaning: filter_min is an inclusive minimum, map_add is the amount to add, sort orders "
    "by value, count counts samples, total sums their values. "
    "An illustration is {subject,metaphor,objects,composition,purpose,alt}. "
    "Propose original educational artwork as conceptual plain language only. Never include code, "
    "repository identifiers, secrets, or exact technical claims in the illustration. "
    "Story nodes reuse claims. Avoid redundant story, decision or comparison blocks."
)


PREDICTION_PILOT = (
    " Optional prediction is {title,question,claim,cases}. Use it only for a decision "
    "whose contrasting outcomes are established by the cited source, not for a static lookup "
    "or a runtime outcome the source cannot confirm. Ask one yes/no question. Use exactly "
    "two contrasting sample cases, each {label,outcome}, with Boolean outcomes. Keep cases "
    "the same except for the detail that changes the result. Claim is the zero-based index "
    "of a cited non-unresolved rule that entails both outcomes. Sample cases illustrate "
    "the rule without running the project. Omit the entire prediction if the evidence is "
    "ambiguous or predicts only one outcome. Do not include code, URLs or external actions."
)


PRACTICE_PRIORITY = (
    " The learner explicitly requested practice. If a cited direct claim establishes "
    "both outcomes of a decision, prioritize one prediction as visual.prediction in "
    "this same response over a story, illustration or numerical experiment. Still "
    "answer the original question. If the source does not establish both outcomes, "
    "leave the prediction out and state the relevant evidence gap. Never invent a case "
    "or infer the outcome of a real incident from static code."
)


class VisualPart(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Node(VisualPart):
    id: Identifier
    label: Label
    object: Literal[
        "actor",
        "message",
        "record",
        "collection",
        "decision",
        "storage",
        "queue",
        "worker",
        "credential",
        "system",
        "source",
    ]
    claim: int = Field(strict=True, ge=0, le=7)


class Link(VisualPart):
    origin: Identifier
    target: Identifier
    label: Label
    claim: int = Field(strict=True, ge=0, le=7)


class Story(VisualPart):
    title: Label
    introduction: Sentence
    nodes: list[Node] = Field(min_length=1, max_length=6)
    links: list[Link] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_connections(self):
        ids = {node.id for node in self.nodes}
        pairs = {(link.origin, link.target) for link in self.links}
        if (
            len(ids) != len(self.nodes)
            or len(pairs) != len(self.links)
            or any(
                link.origin not in ids or link.target not in ids or link.origin == link.target
                for link in self.links
            )
        ):
            raise ValueError("The diagram has invalid connections.")
        return self


class Sample(VisualPart):
    label: Label
    value: Quantity


class Experiment(VisualPart):
    title: Label
    control: Label
    operation: Literal["filter_min", "sort", "map_add", "count", "total"]
    initial: Quantity
    samples: list[Sample] = Field(min_length=2, max_length=5)

    @model_validator(mode="after")
    def unique_samples(self):
        if len({sample.label.casefold() for sample in self.samples}) != len(self.samples):
            raise ValueError("Sample names must be unique.")
        return self


class PredictionCase(VisualPart):
    label: Label
    outcome: bool = Field(strict=True)


class Prediction(VisualPart):
    """A bounded illustration of a decision established by a surviving claim."""

    title: Label
    question: Sentence
    claim: int = Field(strict=True, ge=0, le=7)
    cases: tuple[PredictionCase, PredictionCase]

    @model_validator(mode="after")
    def contrasting_cases(self):
        first, second = self.cases
        if first.label.casefold() == second.label.casefold() or first.outcome == second.outcome:
            raise ValueError("Prediction cases must be distinct and contrast.")
        return self


class Illustration(VisualPart):
    subject: Label
    metaphor: Sentence
    objects: list[Label] = Field(min_length=1, max_length=4)
    composition: Sentence
    purpose: Sentence
    alt: Sentence


def normalize_visual(
    raw, positions: dict[int, int], *, allow_prediction: bool = False
) -> tuple[dict | None, int]:
    if raw is None:
        return None, 0
    if not isinstance(raw, dict):
        return None, 1
    parts = {
        "story": Story,
        "experiment": Experiment,
        "illustration": Illustration,
    }
    if allow_prediction:
        parts["prediction"] = Prediction
    discarded = len(raw.keys() - parts.keys())
    visual = {}
    for name, schema in parts.items():
        if raw.get(name) is None:
            continue
        try:
            part = schema.model_validate(raw[name])
        except ValidationError:
            discarded += 1
            continue
        if isinstance(part, Story):
            refs = [*part.nodes, *part.links]
            if any(item.claim not in positions for item in refs):
                discarded += 1
                continue
            for item in refs:
                item.claim = positions[item.claim]
        if isinstance(part, Prediction):
            if part.claim not in positions:
                discarded += 1
                continue
            part.claim = positions[part.claim]
        visual[name] = part.model_dump(mode="json")
    return visual or None, discarded
