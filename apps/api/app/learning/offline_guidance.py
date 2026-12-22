"""General teaching guidance; none of these statements describe a particular repository."""

# Detailed explanation, technical explanation, misconception, trade-off.
GUIDANCE = {
    "functions": (
        (
            "A caller passes arguments to a function; its return value becomes "
            "available to the caller."
        ),
        (
            "Follow argument binding, branches, side effects and exceptions as well as "
            "the returned value."
        ),
        "Calling a function does not guarantee it returns a value without changing other state.",
        (
            "A small function can clarify a step, but excessive indirection can make a "
            "flow harder to follow."
        ),
    ),
    "modules": (
        "A module makes related names available for other modules to import.",
        (
            "Import resolution and initialization order determine which definitions and "
            "side effects are available."
        ),
        "An import statement alone does not prove that every imported function is called.",
        "Separating modules clarifies ownership but can introduce cycles and extra navigation.",
    ),
    "classes": (
        "A class describes shared behavior; individual instances can hold different data.",
        (
            "Inspect instance construction, method dispatch and invariants when tracing "
            "changes to object state."
        ),
        "A class definition does not itself create an instance or call its methods.",
        "Classes can keep state and behavior together, while simple data may need less structure.",
    ),
    "async": (
        "An async operation may pause at an await point while other work gets a chance to run.",
        (
            "Awaiting suspends a coroutine; scheduling, cancellation and blocking calls "
            "affect concurrency."
        ),
        "Marking a function async does not automatically make blocking work nonblocking.",
        (
            "Async can improve responsiveness during waits, but shared state and "
            "cancellation need care."
        ),
    ),
    "closures": (
        "An inner function can access a value from the scope where it was created.",
        (
            "Captured bindings and object lifetimes affect what an inner function sees "
            "when called later."
        ),
        "A captured variable is not necessarily a frozen copy of its value.",
        "Closures reduce parameter passing but can make retained state less visible.",
    ),
    "exceptions": (
        "An exception moves control to a matching handler or propagates to a caller.",
        "Follow handler specificity, cleanup and re-raising to understand the failure path.",
        "Catching an exception does not necessarily fix the underlying failure.",
        "Local handling adds context, while propagating can let a caller choose recovery.",
    ),
    "type-annotations": (
        "Annotations communicate expected shapes to readers and tools that inspect code.",
        "Static checking, runtime evaluation and validation vary by language and framework.",
        "An annotation alone does not guarantee every runtime value has that type.",
        "More precise types improve checks but require maintenance as interfaces change.",
    ),
    "inheritance": (
        "A derived class can inherit behavior and replace selected methods from a base class.",
        (
            "Method resolution, initialization order and base-class contracts affect "
            "inherited behavior."
        ),
        "A subclass is not automatically safe to substitute for its base in every situation.",
        "Inheritance can reduce duplication but couples implementations to a hierarchy.",
    ),
    "comprehensions": (
        "A comprehension visits items, optionally filters them, and builds a result collection.",
        "Check iterable evaluation, filter order and the output expression separately.",
        "A list comprehension builds a list; it is not the same as a lazy generator expression.",
        "A compact comprehension can be readable, but complex nested logic may fit a loop better.",
    ),
    "context-managers": (
        "A context manager runs entry and exit behavior around a block of work.",
        "Exit behavior can observe exceptions; suppression and cleanup depend on the manager.",
        "A context manager does not necessarily suppress an exception raised in its block.",
        (
            "A manager centralizes cleanup, while explicit try/finally can make "
            "individual steps visible."
        ),
    ),
    "generators": (
        (
            "A generator yields values as a caller asks for them instead of returning "
            "them all at once."
        ),
        (
            "Iteration resumes the suspended generator; exhaustion, exceptions and "
            "cleanup affect callers."
        ),
        "Creating a generator does not necessarily execute all of its body immediately.",
        (
            "Lazy iteration saves memory for large streams but can defer failures and "
            "cannot always be repeated."
        ),
    ),
    "decorators": (
        "A decorator receives a definition and returns or registers a callable or other object.",
        (
            "Decorator evaluation and application order can affect signatures, metadata "
            "and call behavior."
        ),
        "A decorator can register a function without wrapping each call to it.",
        "Decorators centralize repeated behavior but can hide the path a call follows.",
    ),
    "http-routing": (
        "A router matches request details such as the method and path to a handler.",
        "Inspect matching order, parameters, middleware and response handling around the route.",
        "A declared route does not prove that a particular request reached it at runtime.",
        "Explicit routes aid discovery, while many route layers can obscure shared behavior.",
    ),
    "dependency-injection": (
        "A function receives a collaborator from outside rather than creating it internally.",
        "Trace how the dependency is constructed, scoped, provided and cleaned up for each call.",
        "Passing a dependency does not by itself guarantee that it is mocked or isolated.",
        "Injection makes substitutions possible but adds configuration and lifecycle choices.",
    ),
    "component-composition": (
        "A component can render other components and pass information to them as props.",
        "Trace prop ownership, component identity and rendering boundaries through the tree.",
        "A component appearing in source does not prove it is visible in every UI state.",
        "Small components can be reused, but excessive splitting can scatter a simple interaction.",
    ),
    "state-management": (
        "State stores a value between renders; updates can cause the interface to render again.",
        (
            "Trace ownership, update timing and derived values rather than assuming "
            "assignments update immediately."
        ),
        "Changing a local variable is not equivalent to using a state update.",
        (
            "Local state is simple for isolated controls; shared state needs clearer "
            "ownership and synchronization."
        ),
    ),
    "react-effects": (
        "An effect can synchronize a rendered component with something outside React.",
        "Dependencies, cleanup and development-mode replays affect when synchronization runs.",
        "An effect is not required merely to calculate a value from existing props or state.",
        "Effects connect external systems but can add stale values or cleanup bugs when misused.",
    ),
    "dependency-management": (
        "A manifest describes dependencies, and resolution chooses versions for an environment.",
        (
            "Check version constraints, lockfiles, transitive packages and "
            "platform-specific resolution."
        ),
        "Declaring a dependency does not prove that a given code path imports or uses it.",
        "Pinned versions improve reproducibility, but updates still need review and testing.",
    ),
}


def offline_guidance(concept_id: str, depth: str, description: str) -> dict:
    """Return general explanations and do not infer the project's behavior."""
    entry = GUIDANCE.get(concept_id)
    if not entry:
        return {
            "explanation": description,
            "misconceptions": [],
            "tradeoffs": [],
        }
    detailed, technical, misconception, tradeoff = entry
    return {
        "explanation": {"simple": description, "detailed": detailed, "technical": technical}.get(
            depth, description
        ),
        "misconceptions": [misconception],
        "tradeoffs": [tradeoff],
    }


# Detailed example, technical example (simple falls back to CONCEPT_GUIDANCE).
DEPTH_EXAMPLES: dict[str, tuple[str, str]] = {
    "functions": (
        "def total(prices): return sum(prices) takes a list argument and returns its sum.",
        "Compare pure functions that depend only on inputs with ones that mutate shared state or raise.",
    ),
    "modules": (
        "from dates import format_iso imports a single name from another module file.",
        "Inspect top-level code in an imported module to distinguish declarations from import-time side effects.",
    ),
    "classes": (
        "class Cart stores self.items per instance and exposes add() and total() methods.",
        "Check __init__, attribute mutations, and method dispatch to verify instance invariants.",
    ),
    "async": (
        "row = await db.fetch(query) suspends the coroutine until the database call completes.",
        "Distinguish nonblocking awaits from CPU-bound or synchronous I/O that blocks the event loop.",
    ),
    "closures": (
        "def make_limit(n): return lambda x: x > n returns a function retaining n.",
        "Late binding captures the cell reference, not a snapshot of the variable's earlier value.",
    ),
    "exceptions": (
        "try: open(path) except FileNotFoundError: return None handles a specific missing-file error.",
        "Verify handler ordering, finally cleanup, and whether re-raising preserves the original traceback.",
    ),
    "type-annotations": (
        "def greet(name: str) -> str documents input and return types for readers and checkers.",
        "Separate static type-checker guarantees from runtime validation layers such as Pydantic.",
    ),
    "inheritance": (
        "class EmailNotice(Notice) inherits send() and overrides format_body() for email output.",
        "Trace method resolution order (MRO) and super() calls to see which implementation runs.",
    ),
    "comprehensions": (
        "[n for n in nums if n > 0] iterates nums, keeps positive values, and returns a new list.",
        "Compare eager list allocation against generator expressions that yield items lazily.",
    ),
    "context-managers": (
        "with open(path) as handle: data = handle.read() guarantees close() runs when leaving the block.",
        "Check __exit__ return values: returning a truthy value suppresses the raised exception.",
    ),
    "generators": (
        "def rows(stream): for line in stream: yield parse(line) produces one parsed item per next().",
        "Inspect StopIteration exhaustion, generator cleanup on close(), and deferred exception timing.",
    ),
    "decorators": (
        "@log_calls above def save(): passes save to log_calls and binds the returned callable.",
        "Stacked decorators evaluate bottom-up at definition time; check functools.wraps for metadata.",
    ),
    "http-routing": (
        "@app.get('/items') maps HTTP GET requests for /items to the list_items handler.",
        "Check path precedence, parameter parsing, and middleware wrapping around the route handler.",
    ),
    "dependency-injection": (
        "def list_users(db=Depends(get_db)) receives a session supplied by the framework.",
        "Verify dependency lifetime (per-request vs singleton) and teardown order after responses.",
    ),
    "component-composition": (
        "<Page><SearchForm /><ResultList items={items} /></Page> passes data downward via props.",
        "Check key stability, prop identity, and re-render boundaries when parent state updates.",
    ),
    "state-management": (
        "const [query, setQuery] = useState('') preserves input text across renders.",
        "Batched updates apply on the next render; derived values rarely need duplicated state.",
    ),
    "react-effects": (
        "useEffect(() => { const id = setInterval(tick, 1000); return () => clearInterval(id); }, []).",
        "Check dependency completeness, stale closures, and idempotent cleanup under strict replay.",
    ),
    "dependency-management": (
        "A lockfile pins exact versions matching ranges declared in pyproject.toml or package.json.",
        "Trace transitive dependencies, version conflicts, and platform markers during resolution.",
    ),
}


def offline_example(concept_id: str, depth: str, fallback: str) -> str:
    """Return a depth-specific general example without claiming project execution."""
    entry = DEPTH_EXAMPLES.get(concept_id)
    if not entry:
        return fallback
    detailed, technical = entry
    return {"simple": fallback, "detailed": detailed, "technical": technical}.get(depth, fallback)
