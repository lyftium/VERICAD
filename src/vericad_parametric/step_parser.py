"""Minimal deterministic parser for the ISO-10303-21 (STEP Part 21) exchange format.

The parser reads the HEADER and DATA sections, tokenises entity instances
(including complex instances such as (LENGTH_UNIT()NAMED_UNIT(*)...)) and
resolves references. It is intentionally small: it covers the entities emitted
by prismatic B-rep exporters, not the whole of AP214/AP242.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Union

Value = Union[int, float, str, "Ref", "Enum", "Typed", list["Value"], None]


class StepParseError(ValueError):
    """Raised when a file is not well-formed ISO-10303-21."""


@dataclass(frozen=True)
class Ref:
    id: int


@dataclass(frozen=True)
class Enum:
    name: str


@dataclass(frozen=True)
class Typed:
    """Typed parameter such as LENGTH_MEASURE(1.E-06)."""

    name: str
    args: list[Value]


@dataclass
class Record:
    """One simple record: KEYWORD(args)."""

    name: str
    args: list[Value]


@dataclass
class Entity:
    id: int
    records: list[Record]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(r.name for r in self.records)

    def is_a(self, name: str) -> bool:
        return any(r.name == name for r in self.records)

    def record(self, name: str) -> Record:
        for r in self.records:
            if r.name == name:
                return r
        raise KeyError(name)

    @property
    def args(self) -> list[Value]:
        return self.records[0].args


@dataclass
class StepFile:
    header: dict[str, list[Value]]
    entities: dict[int, Entity]
    schema_text: str
    description: list[str] = field(default_factory=list)

    def by_type(self, name: str) -> list[Entity]:
        return [e for _, e in sorted(self.entities.items()) if e.is_a(name)]

    def deref(self, value: Value) -> Entity:
        if not isinstance(value, Ref):
            raise StepParseError(f"expected a reference, got {value!r}")
        try:
            return self.entities[value.id]
        except KeyError as exc:
            raise StepParseError(f"dangling reference #{value.id}") from exc


_TOKEN = re.compile(
    r"""
    \s*(?:
      (?P<ref>\#\d+)
    | (?P<num>[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
    | (?P<string>'(?:[^']|'')*')
    | (?P<enum>\.[A-Z0-9_]+\.)
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    | (?P<punct>[(),;=*$])
    )
    """,
    re.VERBOSE,
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        match = _TOKEN.match(text, pos)
        if match is None or match.end() == pos:
            raise StepParseError(f"unexpected character {text[pos]!r} at offset {pos}")
        kind = match.lastgroup or ""
        tokens.append((kind, match.group(kind)))
        pos = match.end()
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.tokens = tokens
        self.i = 0

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, kind: str | None = None, text: str | None = None) -> tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise StepParseError("unexpected end of input")
        if (kind is not None and tok[0] != kind) or (text is not None and tok[1] != text):
            raise StepParseError(f"unexpected token {tok[1]!r}")
        self.i += 1
        return tok

    def _args(self) -> list[Value]:
        self.take("punct", "(")
        args: list[Value] = []
        if self.peek() != ("punct", ")"):
            args.append(self.value())
            while self.peek() == ("punct", ","):
                self.i += 1
                args.append(self.value())
        self.take("punct", ")")
        return args

    def value(self) -> Value:
        tok = self.peek()
        if tok is None:
            raise StepParseError("unexpected end of input")
        kind, text = tok
        if kind == "punct" and text == "(":
            return self._args()
        self.i += 1
        if kind == "ref":
            return Ref(int(text[1:]))
        if kind == "num":
            if any(c in text for c in ".eE"):
                return float(text)
            return int(text)
        if kind == "string":
            return text[1:-1].replace("''", "'")
        if kind == "enum":
            return Enum(text[1:-1])
        if kind == "punct" and text in "*$":
            return None
        if kind == "name":
            return Typed(text, self._args())
        raise StepParseError(f"unexpected token {text!r}")

    def records(self) -> list[Record]:
        records: list[Record] = []
        if self.peek() == ("punct", "("):
            self.i += 1
            while self.peek() != ("punct", ")"):
                records.append(self._record())
            self.i += 1
        else:
            records.append(self._record())
        return records

    def _record(self) -> Record:
        name = self.take("name")[1]
        return Record(name, self._args())


def _strip_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)


def _split_statements(text: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    in_string = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "'":
            if in_string and i + 1 < len(text) and text[i + 1] == "'":
                buf.append("''")
                i += 2
                continue
            in_string = not in_string
        if ch == ";" and not in_string:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
        else:
            buf.append(ch)
        i += 1
    if "".join(buf).strip():
        raise StepParseError("unterminated statement")
    return statements


def _section(statements: list[str], name: str) -> list[str]:
    try:
        start = statements.index(name)
    except ValueError as exc:
        raise StepParseError(f"missing {name} section") from exc
    try:
        end = statements.index("ENDSEC", start)
    except ValueError as exc:
        raise StepParseError(f"missing ENDSEC after {name}") from exc
    return statements[start + 1:end]


def parse_step(text: str) -> StepFile:
    """Parse STEP text into a StepFile."""
    text = _strip_comments(text)
    statements = _split_statements(text)
    if not statements or statements[0] != "ISO-10303-21":
        raise StepParseError("not an ISO-10303-21 file")
    if statements[-1] != "END-ISO-10303-21":
        raise StepParseError("missing END-ISO-10303-21 terminator")

    header: dict[str, list[Value]] = {}
    for stmt in _section(statements, "HEADER"):
        records = _Parser(_tokenize(stmt)).records()
        if len(records) != 1:
            raise StepParseError("malformed header entry")
        header[records[0].name] = records[0].args

    entities: dict[int, Entity] = {}
    for stmt in _section(statements, "DATA"):
        if not stmt.startswith("#"):
            raise StepParseError(f"malformed data statement {stmt[:40]!r}")
        eq = stmt.find("=")
        if eq < 0:
            raise StepParseError("data statement without '='")
        try:
            eid = int(stmt[1:eq].strip())
        except ValueError as exc:
            raise StepParseError("invalid entity identifier") from exc
        if eid in entities:
            raise StepParseError(f"duplicate entity #{eid}")
        parser = _Parser(_tokenize(stmt[eq + 1:]))
        records = parser.records()
        if parser.peek() is not None:
            raise StepParseError(f"trailing tokens in entity #{eid}")
        entities[eid] = Entity(eid, records)

    schema_text = ""
    schema_args = header.get("FILE_SCHEMA")
    if schema_args and isinstance(schema_args[0], list) and schema_args[0]:
        first = schema_args[0][0]
        if isinstance(first, str):
            schema_text = first
    description: list[str] = []
    desc_args = header.get("FILE_DESCRIPTION")
    if desc_args and isinstance(desc_args[0], list):
        description = [d for d in desc_args[0] if isinstance(d, str)]
    return StepFile(
        header=header, entities=entities, schema_text=schema_text, description=description
    )
