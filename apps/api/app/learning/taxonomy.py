from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Topic:
    id: str
    name: str
    category: str
    description: str
    prerequisites: tuple[str, ...] = ()


ALIASES = {
    "modules": ("module boundaries", "imports"),
    "comprehensions": ("collection comprehensions", "list comprehensions"),
    "context-managers": ("with statements", "resource scopes"),
    "http-routing": ("request routing", "endpoint routing"),
    "async": ("async programming", "asynchronous execution"),
    "dependency-injection": ("DI",),
}


TAXONOMY = (
    Topic("functions", "Functions", "Programming", "Group a callable unit of behavior."),
    Topic("modules", "Modules", "Architecture", "Organize definitions behind import boundaries."),
    Topic("classes", "Classes", "Programming", "Bundle state and behavior into a type."),
    Topic(
        "async",
        "Asynchronous programming",
        "Programming",
        "Coordinate operations that may suspend while waiting for a result.",
        ("functions",),
    ),
    Topic(
        "closures",
        "Closures",
        "Programming",
        "Retain access to a name from an enclosing function scope.",
        ("functions",),
    ),
    Topic(
        "exceptions",
        "Exception handling",
        "Programming",
        "Respond to failures and define how errors propagate.",
    ),
    Topic(
        "type-annotations",
        "Type annotations",
        "Programming",
        "Describe expected inputs and outputs for tools and readers.",
        ("functions",),
    ),
    Topic(
        "inheritance",
        "Inheritance",
        "Programming",
        "Extend behavior from a base class.",
        ("classes",),
    ),
    Topic(
        "comprehensions",
        "Comprehensions",
        "Programming",
        "Construct a collection from iteration and optional filtering.",
    ),
    Topic(
        "context-managers",
        "Context managers",
        "Programming",
        "Scope acquisition and cleanup to a block.",
        ("exceptions",),
    ),
    Topic(
        "generators",
        "Generators",
        "Programming",
        "Yield values incrementally from a suspended function.",
        ("functions",),
    ),
    Topic(
        "decorators",
        "Decorators",
        "Programming",
        "Wrap or register a function or class at definition time.",
        ("functions",),
    ),
    Topic(
        "http-routing",
        "HTTP routing",
        "Backend",
        "Map an HTTP method and URL path to application code.",
        ("functions",),
    ),
    Topic(
        "dependency-injection",
        "Dependency injection",
        "Architecture",
        "Supply a function or object's collaborators from outside its implementation.",
        ("functions",),
    ),
    Topic(
        "component-composition",
        "Component composition",
        "Frontend",
        "Combine UI components into a tree of reusable behavior.",
        ("functions",),
    ),
    Topic(
        "state-management",
        "State management",
        "Frontend",
        "Keep data across rendering and coordinate updates.",
        ("component-composition",),
    ),
    Topic(
        "react-effects",
        "React effects",
        "Frontend",
        "Synchronize a component with a system outside React's render cycle.",
        ("component-composition",),
    ),
    Topic(
        "dependency-management",
        "Dependency management",
        "Architecture",
        "Declare and resolve libraries through explicit package boundaries.",
        ("modules",),
    ),
)
