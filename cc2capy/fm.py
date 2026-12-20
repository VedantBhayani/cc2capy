"""Frontmatter helpers.

`capy_fields` reproduces how the Capy desktop app 0.12.1 reads skill and rule frontmatter,
so cc2capy can tell whether Capy will see a skill's name and description. `fields` reads
Claude Code frontmatter for the keys cc2capy needs.
"""

from __future__ import annotations

import re

FRONTMATTER = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n)?")
KEY_LINE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)\s*:\s*(.*)$")
LIST_ITEM = re.compile(r"^\s*-\s*(.+)$")
CONTINUATION_LOOKS_LIKE_KEY = re.compile(r"^\s*(?:-(?:\s|$)|[A-Za-z][A-Za-z0-9_-]*\s*:(?:\s|$))")


def split(text: str) -> tuple[str | None, str]:
    """Returns (frontmatter text or None, body)."""
    m = FRONTMATTER.match(text)
    if m is None:
        return None, text
    return m.group(1), text[m.end():]


def _unquote(value: str) -> str:
    return re.sub(r"^[\"']|[\"']$", "", value)


def capy_fields(text: str) -> dict:
    """What Capy reads from a SKILL.md or rule file: name, description, globs, alwaysApply."""
    m = FRONTMATTER.match(text)
    raw = m.group(1) if m else ""
    values: dict[str, str] = {}
    globs: list[str] = []
    list_key: str | None = None
    block: dict | None = None

    def flush() -> None:
        nonlocal block
        if block is None:
            return
        joined = (" " if block["folded"] else "\n").join(block["lines"]).strip()
        if block["key"] not in values and not (block["plain"] and joined == ""):
            values[block["key"]] = _unquote(joined) if block["plain"] else joined
        block = None

    for line in re.split(r"\r?\n", raw):
        if block is not None and not block["plain"] and line.strip() == "":
            block["lines"].append("")
            continue
        if block is not None and re.match(r"^\s+\S", line) and not (block["plain"] and CONTINUATION_LOOKS_LIKE_KEY.match(line)):
            block["lines"].append(line.strip())
            continue
        flush()
        item = LIST_ITEM.match(line)
        if item:
            if list_key == "globs":
                globs.append(_unquote(item.group(1).strip()))
            continue
        kv = KEY_LINE.match(line)
        if kv is None:
            continue
        key, value = kv.group(1), kv.group(2).strip()
        list_key = key if value == "" else None
        if value == "":
            block = {"key": key, "folded": True, "plain": True, "lines": []}
            continue
        if value in (">", ">-", "|", "|-"):
            block = {"key": key, "folded": value.startswith(">"), "plain": False, "lines": []}
            continue
        if key == "globs":
            globs.extend(_unquote(u.strip()) for u in re.sub(r"^\[|\]$", "", value).split(","))
        elif key not in values:
            values[key] = _unquote(value)
    flush()
    return {
        "name": values.get("name"),
        "description": values.get("description"),
        "globs": [g for g in globs if g != ""],
        "alwaysApply": values.get("alwaysApply", "").lower() == "true",
        "keys": list(values.keys()) + (["globs"] if globs else []),
    }


def split_flow_list(text: str) -> list[str]:
    """Splits "a, b" or "[a, "b,{c,d}"]" on commas outside quotes and braces."""
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    parts: list[str] = []
    current = ""
    depth = 0
    quote: str | None = None
    for c in text:
        if quote:
            current += c
            if c == quote:
                quote = None
            continue
        if c in "\"'":
            quote = c
            current += c
        elif c == "{":
            depth += 1
            current += c
        elif c == "}":
            depth -= 1
            current += c
        elif c == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += c
    parts.append(current)
    out = []
    for p in parts:
        p = p.strip()
        if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'":
            p = p[1:-1]
        if p:
            out.append(p)
    return out


def fields(fm_text: str | None) -> dict[str, object]:
    """Top-level keys of Claude Code frontmatter: strings, lists of strings, or block text."""
    result: dict[str, object] = {}
    if not fm_text:
        return result
    lines = re.split(r"\r?\n", fm_text)
    i = 0
    while i < len(lines):
        kv = KEY_LINE.match(lines[i])
        if kv is None:
            i += 1
            continue
        key, value = kv.group(1), kv.group(2).strip()
        i += 1
        if value in ("", ">", ">-", "|", "|-", ">+", "|+"):
            block = []
            while i < len(lines) and (lines[i].strip() == "" or re.match(r"^\s+", lines[i])):
                block.append(lines[i])
                i += 1
            items = [LIST_ITEM.match(b) for b in block if b.strip()]
            if value == "" and items and all(items):
                result[key] = [_strip_quotes(m.group(1).strip()) for m in items]
            else:
                sep = " " if value.startswith(">") or value == "" else "\n"
                result[key] = sep.join(b.strip() for b in block).strip()
        elif value.startswith("["):
            result[key] = split_flow_list(value)
        else:
            result[key] = _strip_quotes(value)
    return result


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def first_nonempty_line(body: str) -> str | None:
    for line in body.splitlines():
        if line.strip():
            return line.strip()
    return None


def expand_braces(pattern: str) -> list[str]:
    """Expands {a,b} groups the way Claude Code expands rule paths."""
    m = re.search(r"\{([^{}]*)\}", pattern)
    if m is None or "," not in m.group(1):
        return [pattern]
    out: list[str] = []
    for option in m.group(1).split(","):
        out.extend(expand_braces(pattern[: m.start()] + option + pattern[m.end():]))
    return out


def folded_description(text: str) -> str:
    """A description written so both YAML and Capy's parser read the same text."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        if current and len(current) + 1 + len(word) > 90:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}" if current else word
    if current:
        lines.append(current)
    return "description: >-\n" + "\n".join(f"  {line}" for line in lines)
