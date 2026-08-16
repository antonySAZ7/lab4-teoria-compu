from __future__ import annotations

import argparse
import html
import os
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path


EPSILON = "ε"
CONCAT = "."
BINARY_OPERATORS = {"|", CONCAT}
UNARY_OPERATORS = {"*", "+", "?"}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


@dataclass
class RegexNode:
    kind: str
    value: str | None = None
    left: "RegexNode | None" = None
    right: "RegexNode | None" = None


@dataclass(frozen=True)
class Transition:
    source: int
    symbol: str
    target: int


@dataclass
class NFA:
    start: int
    accept: int
    transitions: list[Transition]

    @property
    def states(self) -> set[int]:
        result = {self.start, self.accept}
        for transition in self.transitions:
            result.add(transition.source)
            result.add(transition.target)
        return result


@dataclass
class Fragment:
    start: int
    accept: int
    transitions: list[Transition]


class StateFactory:
    def __init__(self) -> None:
        self.next_state = 0

    def new(self) -> int:
        state = self.next_state
        self.next_state += 1
        return state


def normalize_regex(expression: str) -> str:
    expression = expression.strip()
    replacements = {
        "∗": "*",
        "·": CONCAT,
        "•": CONCAT,
        "∪": "|",
        "λ": EPSILON,
    }
    for old, new in replacements.items():
        expression = expression.replace(old, new)
    expression = re.sub(r"\bepsilon\b", EPSILON, expression, flags=re.IGNORECASE)
    expression = re.sub(r"\beps\b", EPSILON, expression, flags=re.IGNORECASE)
    return "".join(expression.split())


def is_symbol(token: str) -> bool:
    return token not in {"(", ")", "|", CONCAT, "*", "+", "?"}


def tokenize(expression: str) -> list[str]:
    expression = normalize_regex(expression)
    if not expression:
        raise ValueError("La expresion regular esta vacia.")

    tokens: list[str] = []
    i = 0
    while i < len(expression):
        if expression.startswith(EPSILON, i):
            tokens.append(EPSILON)
            i += len(EPSILON)
            continue
        char = expression[i]
        if char in {"(", ")", "|", CONCAT, "*", "+", "?"}:
            tokens.append(char)
        else:
            tokens.append(char)
        i += 1
    return tokens


def with_implicit_concat(tokens: list[str]) -> list[str]:
    result: list[str] = []
    for i, token in enumerate(tokens):
        if i > 0:
            previous = tokens[i - 1]
            previous_ends_expr = is_symbol(previous) or previous == ")" or previous in UNARY_OPERATORS
            token_starts_expr = is_symbol(token) or token == "("
            if previous_ends_expr and token_starts_expr:
                result.append(CONCAT)
        result.append(token)
    return result


def parse_regex(expression: str) -> RegexNode:
    tokens = with_implicit_concat(tokenize(expression))
    operators: list[str] = []
    nodes: list[RegexNode] = []
    precedence = {"|": 1, CONCAT: 2}

    def apply_binary() -> None:
        if not operators:
            raise ValueError("Falta operador.")
        operator = operators.pop()
        if len(nodes) < 2:
            raise ValueError(f"Faltan operandos para '{operator}'.")
        right = nodes.pop()
        left = nodes.pop()
        nodes.append(RegexNode(operator, left=left, right=right))

    for token in tokens:
        if is_symbol(token):
            nodes.append(RegexNode("symbol", value=token))
        elif token == "(":
            operators.append(token)
        elif token == ")":
            while operators and operators[-1] != "(":
                apply_binary()
            if not operators:
                raise ValueError("Parentesis de cierre sin apertura.")
            operators.pop()
        elif token in UNARY_OPERATORS:
            if not nodes:
                raise ValueError(f"Falta operando para '{token}'.")
            child = nodes.pop()
            nodes.append(RegexNode(token, left=child))
        elif token in BINARY_OPERATORS:
            while (
                operators
                and operators[-1] != "("
                and precedence[operators[-1]] >= precedence[token]
            ):
                apply_binary()
            operators.append(token)
        else:
            raise ValueError(f"Token desconocido: {token}")

    while operators:
        if operators[-1] == "(":
            raise ValueError("Parentesis de apertura sin cierre.")
        apply_binary()

    if len(nodes) != 1:
        raise ValueError("La expresion regular no se pudo parsear completamente.")
    return nodes[0]


def thompson(node: RegexNode, factory: StateFactory) -> Fragment:
    if node.kind == "symbol":
        start = factory.new()
        accept = factory.new()
        symbol = EPSILON if node.value == EPSILON else str(node.value)
        return Fragment(start, accept, [Transition(start, symbol, accept)])

    if node.kind == CONCAT:
        left = thompson(required(node.left), factory)
        right = thompson(required(node.right), factory)
        return Fragment(
            left.start,
            right.accept,
            left.transitions
            + right.transitions
            + [Transition(left.accept, EPSILON, right.start)],
        )

    if node.kind == "|":
        left = thompson(required(node.left), factory)
        right = thompson(required(node.right), factory)
        start = factory.new()
        accept = factory.new()
        return Fragment(
            start,
            accept,
            left.transitions
            + right.transitions
            + [
                Transition(start, EPSILON, left.start),
                Transition(start, EPSILON, right.start),
                Transition(left.accept, EPSILON, accept),
                Transition(right.accept, EPSILON, accept),
            ],
        )

    if node.kind == "*":
        child = thompson(required(node.left), factory)
        start = factory.new()
        accept = factory.new()
        return Fragment(
            start,
            accept,
            child.transitions
            + [
                Transition(start, EPSILON, child.start),
                Transition(start, EPSILON, accept),
                Transition(child.accept, EPSILON, child.start),
                Transition(child.accept, EPSILON, accept),
            ],
        )

    if node.kind == "+":
        child = thompson(required(node.left), factory)
        start = factory.new()
        accept = factory.new()
        return Fragment(
            start,
            accept,
            child.transitions
            + [
                Transition(start, EPSILON, child.start),
                Transition(child.accept, EPSILON, child.start),
                Transition(child.accept, EPSILON, accept),
            ],
        )

    if node.kind == "?":
        child = thompson(required(node.left), factory)
        start = factory.new()
        accept = factory.new()
        return Fragment(
            start,
            accept,
            child.transitions
            + [
                Transition(start, EPSILON, child.start),
                Transition(start, EPSILON, accept),
                Transition(child.accept, EPSILON, accept),
            ],
        )

    raise ValueError(f"Nodo no soportado: {node.kind}")


def required(node: RegexNode | None) -> RegexNode:
    if node is None:
        raise ValueError("Nodo incompleto en el arbol.")
    return node


def build_nfa(expression: str) -> NFA:
    tree = parse_regex(expression)
    fragment = thompson(tree, StateFactory())
    return NFA(fragment.start, fragment.accept, fragment.transitions)


def normalize_word(word: str | None) -> str:
    if word is None:
        return ""
    word = word.strip()
    if word.lower() in {"", EPSILON, "eps", "epsilon", "lambda", "λ"}:
        return ""
    return "".join(word.split())


def epsilon_closure(nfa: NFA, states: set[int]) -> set[int]:
    adjacency: dict[int, list[int]] = defaultdict(list)
    for transition in nfa.transitions:
        if transition.symbol == EPSILON:
            adjacency[transition.source].append(transition.target)

    closure = set(states)
    stack = list(states)
    while stack:
        state = stack.pop()
        for target in adjacency[state]:
            if target not in closure:
                closure.add(target)
                stack.append(target)
    return closure


def simulate(nfa: NFA, word: str) -> bool:
    transitions: dict[tuple[int, str], list[int]] = defaultdict(list)
    for transition in nfa.transitions:
        if transition.symbol != EPSILON:
            transitions[(transition.source, transition.symbol)].append(transition.target)

    current = epsilon_closure(nfa, {nfa.start})
    for symbol in word:
        moved: set[int] = set()
        for state in current:
            moved.update(transitions[(state, symbol)])
        current = epsilon_closure(nfa, moved)
        if not current:
            break
    return nfa.accept in current


def state_positions(nfa: NFA) -> dict[int, tuple[int, int]]:
    adjacency: dict[int, list[int]] = defaultdict(list)
    for transition in nfa.transitions:
        adjacency[transition.source].append(transition.target)

    distances = {nfa.start: 0}
    queue = deque([nfa.start])
    while queue:
        source = queue.popleft()
        for target in adjacency[source]:
            if target not in distances:
                distances[target] = distances[source] + 1
                queue.append(target)

    for state in sorted(nfa.states):
        distances.setdefault(state, 0)

    by_level: dict[int, list[int]] = defaultdict(list)
    for state, distance in distances.items():
        by_level[distance].append(state)

    positions: dict[int, tuple[int, int]] = {}
    x_gap = 145
    y_gap = 90
    margin_x = 80
    margin_y = 70
    max_rows = max(len(states) for states in by_level.values())
    total_height = margin_y * 2 + max(1, max_rows - 1) * y_gap

    for level, states in by_level.items():
        ordered = sorted(states)
        column_height = max(1, len(ordered) - 1) * y_gap
        start_y = (total_height - column_height) // 2
        for row, state in enumerate(ordered):
            positions[state] = (margin_x + level * x_gap, start_y + row * y_gap)
    return positions


def render_svg(nfa: NFA, expression: str, output_path: Path) -> None:
    positions = state_positions(nfa)
    width = max(x for x, _ in positions.values()) + 120
    height = max(y for _, y in positions.values()) + 90
    radius = 24

    grouped: dict[tuple[int, int], list[str]] = defaultdict(list)
    for transition in nfa.transitions:
        grouped[(transition.source, transition.target)].append(transition.symbol)

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<defs>",
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto" markerUnits="strokeWidth">',
        '<path d="M0,0 L0,6 L9,3 z" fill="#222" />',
        "</marker>",
        "</defs>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="20" y="28" font-family="Arial, sans-serif" font-size="16" fill="#111">AFN Thompson: {html.escape(expression)}</text>',
    ]

    # Flecha de entrada al estado inicial.
    start_x, start_y = positions[nfa.start]
    lines.append(
        f'<line x1="{start_x - 60}" y1="{start_y}" x2="{start_x - radius - 6}" y2="{start_y}" '
        'stroke="#222" stroke-width="2" marker-end="url(#arrow)"/>'
    )

    for index, ((source, target), symbols) in enumerate(sorted(grouped.items())):
        x1, y1 = positions[source]
        x2, y2 = positions[target]
        label = html.escape(",".join(symbols))
        if source == target:
            path = (
                f"M{x1},{y1 - radius} "
                f"C{x1 - 45},{y1 - 75} {x1 + 45},{y1 - 75} {x1},{y1 - radius}"
            )
            label_x, label_y = x1, y1 - 78
        else:
            dx = x2 - x1
            dy = y2 - y1
            length = max((dx * dx + dy * dy) ** 0.5, 1)
            start_edge_x = x1 + radius * dx / length
            start_edge_y = y1 + radius * dy / length
            end_edge_x = x2 - radius * dx / length
            end_edge_y = y2 - radius * dy / length
            curve = 0
            if x2 <= x1 or abs(y2 - y1) > 5:
                curve = 36 if index % 2 == 0 else -36
            control_x = (start_edge_x + end_edge_x) / 2
            control_y = (start_edge_y + end_edge_y) / 2 - curve
            path = (
                f"M{start_edge_x:.1f},{start_edge_y:.1f} "
                f"Q{control_x:.1f},{control_y:.1f} {end_edge_x:.1f},{end_edge_y:.1f}"
            )
            label_x, label_y = control_x, control_y - 8
        lines.append(
            f'<path d="{path}" fill="none" stroke="#222" stroke-width="2" marker-end="url(#arrow)"/>'
        )
        lines.append(
            f'<text x="{label_x:.1f}" y="{label_y:.1f}" text-anchor="middle" '
            'font-family="Arial, sans-serif" font-size="15" fill="#0f5132">'
            f"{label}</text>"
        )

    for state in sorted(nfa.states):
        x, y = positions[state]
        fill = "#e8f1ff" if state == nfa.start else "#ffffff"
        stroke = "#111"
        lines.append(
            f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
        )
        if state == nfa.accept:
            lines.append(
                f'<circle cx="{x}" cy="{y}" r="{radius - 6}" fill="none" stroke="{stroke}" stroke-width="2"/>'
            )
        lines.append(
            f'<text x="{x}" y="{y + 5}" text-anchor="middle" '
            'font-family="Arial, sans-serif" font-size="14" fill="#111">'
            f"q{state}</text>"
        )

    lines.append("</svg>")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def split_input_line(line: str) -> tuple[str, str | None]:
    for separator in ["=>", ";", "\t"]:
        if separator in line:
            expression, word = line.split(separator, 1)
            return expression.strip(), word.strip()
    return line.strip(), None


def read_cases(input_path: Path, fallback_word: str | None) -> list[tuple[str, str]]:
    cases: list[tuple[str, str]] = []
    for line_number, raw_line in enumerate(input_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        expression, word = split_input_line(line)
        if word is None:
            if fallback_word is not None:
                word = fallback_word
            elif sys.stdin.isatty():
                word = input(f"Ingrese w para la expresion de la linea {line_number} ({expression}): ")
            else:
                word = ""
        cases.append((expression, normalize_word(word)))
    return cases


def run() -> int:
    parser = argparse.ArgumentParser(
        description="Construye AFN por Thompson, genera SVG y simula cadenas."
    )
    parser.add_argument("archivo", nargs="?", default="expresiones.txt", help="Archivo de entrada.")
    parser.add_argument(
        "-w",
        "--cadena",
        help="Cadena comun para las lineas que no incluyan cadena en el archivo.",
    )
    parser.add_argument("-o", "--out", default="salida", help="Carpeta de salida para las imagenes SVG.")
    parser.add_argument("--open", action="store_true", help="Abrir las imagenes SVG al terminar.")
    args = parser.parse_args()

    input_path = Path(args.archivo)
    if not input_path.exists():
        print(f"No existe el archivo de entrada: {input_path}", file=sys.stderr)
        return 1

    output_dir = Path(args.out)
    output_dir.mkdir(parents=True, exist_ok=True)
    cases = read_cases(input_path, args.cadena)

    if not cases:
        print("El archivo no contiene casos para procesar.", file=sys.stderr)
        return 1

    for index, (expression, word) in enumerate(cases, start=1):
        try:
            nfa = build_nfa(expression)
            image_path = output_dir / f"afn_{index}.svg"
            render_svg(nfa, expression, image_path)
            accepted = simulate(nfa, word)
        except ValueError as error:
            print(f"\nAFN {index}")
            print(f"r = {expression}")
            print(f"Error: {error}")
            continue

        printable_word = word if word else EPSILON
        print(f"\nAFN {index}")
        print(f"r = {expression}")
        print(f"w = {printable_word}")
        print(f"Imagen: {image_path}")
        print(f"Resultado: {'sí' if accepted else 'no'}")

        if args.open:
            os.startfile(image_path.resolve())  # type: ignore[attr-defined]

    return 0


if __name__ == "__main__":
    raise SystemExit(run())
