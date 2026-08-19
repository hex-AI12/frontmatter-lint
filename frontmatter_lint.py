#!/usr/bin/env python3
"""Dependency-free Markdown frontmatter linter."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Issue:
    path: str
    line: int
    code: str
    message: str


def iter_markdown(paths: Iterable[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_file() and path.suffix.lower() in {".md", ".markdown"}:
            files.append(path)
        elif path.is_dir():
            files.extend(
                p for p in path.rglob("*")
                if p.is_file() and p.suffix.lower() in {".md", ".markdown"}
                and not any(part.startswith(".") for part in p.parts)
            )
    return sorted(set(files))


def strip_inline_comment(value: str) -> str:
    """Remove YAML-style inline comments from scalar values.

    A ``#`` starts a comment when it appears outside quotes and is preceded by
    whitespace (or starts the value). Literal ``#`` characters inside quoted
    strings, or embedded in unquoted words, are preserved.
    """
    quote: str | None = None
    escaped = False
    for idx, char in enumerate(value):
        if escaped:
            escaped = False
            continue
        if quote == '"' and char == "\\":
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            continue
        if char == "#" and (idx == 0 or value[idx - 1].isspace()):
            return value[:idx].rstrip()
    return value.strip()


def strip_quotes(value: str) -> str:
    value = strip_inline_comment(value)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def is_empty(value: str) -> bool:
    return strip_quotes(value) in {"", "[]", "{}", "null", "Null", "NULL", "~"}


def looks_like_tags(value: str) -> bool:
    value = strip_inline_comment(value)
    if is_empty(value):
        return False
    if value.startswith("["):
        return value.endswith("]") and bool(value[1:-1].strip())
    if "\n" in value:
        items = [line.strip() for line in value.splitlines() if line.strip()]
        return bool(items) and all(
            item.startswith("-") and bool(item[1:].strip()) for item in items
        )
    return True


def validate_date(value: str) -> bool:
    value = strip_quotes(value)
    if not DATE_RE.match(value):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def parse_frontmatter(path: Path, text: str, allow_missing: bool) -> tuple[dict[str, tuple[str, int]], list[Issue]]:
    issues: list[Issue] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        if not allow_missing:
            issues.append(Issue(str(path), 1, "missing-frontmatter", "file does not start with frontmatter delimiter '---'"))
        return {}, issues

    end_index = None
    for idx, line in enumerate(lines[1:], start=2):
        if line.strip() == "---":
            end_index = idx
            break
    if end_index is None:
        issues.append(Issue(str(path), 1, "unterminated-frontmatter", "frontmatter block is missing closing delimiter '---'"))
        return {}, issues

    values: dict[str, tuple[str, int]] = {}
    current_key: str | None = None
    for line_no, line in enumerate(lines[1:end_index - 1], start=2):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[:1].isspace() and stripped.startswith("-") and current_key:
            current_value, key_line = values[current_key]
            if current_value and not current_value.startswith("-"):
                issues.append(
                    Issue(
                        str(path),
                        line_no,
                        "malformed-line",
                        "list item continuation requires an empty list key",
                    )
                )
                current_key = None
                continue
            values[current_key] = (
                f"{current_value}\n{stripped}" if current_value else stripped,
                key_line,
            )
            continue
        if ":" not in line:
            issues.append(Issue(str(path), line_no, "malformed-line", "frontmatter line must contain key: value"))
            current_key = None
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not KEY_RE.match(key):
            issues.append(Issue(str(path), line_no, "bad-key", f"invalid key name '{key}'"))
            current_key = None
            continue
        if key in values:
            issues.append(Issue(str(path), line_no, "duplicate-key", f"duplicate key '{key}'"))
            current_key = None
            continue
        values[key] = (value, line_no)
        current_key = key
    return values, issues


def lint_file(path: Path, args: argparse.Namespace) -> list[Issue]:
    text = path.read_text(encoding="utf-8", errors="replace")
    values, issues = parse_frontmatter(path, text, args.allow_missing)
    if not values:
        return issues

    for key in args.required:
        if key not in values:
            issues.append(Issue(str(path), 1, "missing-required-key", f"required key '{key}' is missing"))

    for key in args.non_empty:
        if key in values and is_empty(values[key][0]):
            issues.append(Issue(str(path), values[key][1], "empty-value", f"key '{key}' must not be empty"))

    for key in args.date_key:
        if key in values and not validate_date(values[key][0]):
            issues.append(Issue(str(path), values[key][1], "bad-date", f"key '{key}' must be an ISO date like YYYY-MM-DD"))

    for key in args.tags_key:
        if key in values and not looks_like_tags(values[key][0]):
            issues.append(Issue(str(path), values[key][1], "bad-tags", f"key '{key}' must contain at least one tag"))

    return issues


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lint Markdown YAML-style frontmatter without dependencies.")
    parser.add_argument("paths", nargs="+", help="Markdown files or directories to scan")
    parser.add_argument("--required", action="append", default=[], help="required frontmatter key; repeatable")
    parser.add_argument("--non-empty", action="append", default=["title"], help="key that must not be empty; repeatable (default: title)")
    parser.add_argument("--date-key", action="append", default=["created", "updated"], help="key to validate as YYYY-MM-DD; repeatable")
    parser.add_argument("--tags-key", action="append", default=["tags"], help="key to validate as tags; repeatable")
    parser.add_argument("--allow-missing", action="store_true", help="do not fail files that have no frontmatter")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="output format")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    files = iter_markdown(args.paths)
    if not files:
        print("No markdown files found.", file=sys.stderr)
        return 2

    issues: list[Issue] = []
    for path in files:
        issues.extend(lint_file(path, args))

    if args.format == "json":
        print(json.dumps({"files_scanned": len(files), "issue_count": len(issues), "issues": [asdict(i) for i in issues]}, indent=2))
    elif issues:
        for issue in issues:
            print(f"{issue.path}:{issue.line}: {issue.code}: {issue.message}")
    else:
        print(f"OK: scanned {len(files)} markdown file(s); no frontmatter issues found")

    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
