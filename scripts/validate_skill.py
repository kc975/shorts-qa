#!/usr/bin/env python3
"""Check that this folder follows the Agent Skills format, and that its app presets work. No add-ons needed.

Usage: python3 validate_skill.py [SKILL_FOLDER]
Exit codes: 0 = valid, 1 = problems found.

Python has no built-in YAML reader, so this accepts only simple one-line
"key: value" headers plus one indented block for metadata. That is stricter
than YAML itself, and it is not a replacement for the official validator.
"""
import json
import re
import sys
from pathlib import Path

import presets

ALLOWED = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
MAX_NAME, MAX_DESCRIPTION, MAX_COMPATIBILITY, MAX_BODY_LINES = 64, 1024, 500, 500


def read_value(text, line_number):
    """Read one simple YAML value as text, or raise ValueError."""
    if text.startswith('"'):
        try:
            return json.loads(text)  # Simple double-quoted YAML text is also valid JSON.
        except ValueError:
            raise ValueError(f"line {line_number}: broken double-quoted text")
    if text.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", text):
            raise ValueError(f"line {line_number}: broken single-quoted text")
        return text[1:-1].replace("''", "'")
    if text[0] in "[]{}>|*&!%#`@,?-" or ": " in text or " #" in text or text.endswith(":"):
        raise ValueError(f"line {line_number}: put this value in double quotes")
    return text


def read_header(lines):
    """Turn the lines between the --- marks into a dictionary."""
    fields, block = {}, None
    for line_number, line in enumerate(lines, 2):
        if not line.strip():
            continue
        match = re.fullmatch(r"( *)([A-Za-z0-9_-]+):(?: +(.*?))? *", line)
        if not match:
            raise ValueError(f"line {line_number}: expected a simple 'key: value' line")
        indent, key, text = match.groups()
        if indent and block is None:
            raise ValueError(f"line {line_number}: unexpected indent")
        target = block if indent else fields
        if key in target:
            raise ValueError(f"line {line_number}: '{key}' appears twice")
        if text:
            target[key] = read_value(text, line_number)
            block = block if indent else None
        elif indent:
            raise ValueError(f"line {line_number}: '{key}' is empty")
        else:
            block = fields[key] = {}
    return fields


def check_fields(fields, folder_name):
    problems = [f"field '{key}' is not part of the standard" for key in fields if key not in ALLOWED]
    for key, limit in (("name", MAX_NAME), ("description", MAX_DESCRIPTION),
                       ("compatibility", MAX_COMPATIBILITY)):
        value = fields.get(key)
        if value is None and key == "compatibility":
            continue
        if not isinstance(value, str) or not value.strip():
            problems.append(f"'{key}' is missing or empty")
        elif len(value) > limit:
            problems.append(f"'{key}' is {len(value)} characters (limit {limit})")
    name = fields.get("name")
    if isinstance(name, str) and name:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            problems.append("'name' may only use lowercase letters, numbers and single hyphens")
        if name != folder_name:
            problems.append(f"'name' is '{name}' but the folder is '{folder_name}'")
    if not isinstance(fields.get("metadata", {}), dict):
        problems.append("'metadata' must be an indented block")
    return problems


def check_links(root):
    """Find relative Markdown links that are broken or leave the folder."""
    problems = []
    for page in sorted(root.rglob("*.md")):
        place = page.relative_to(root)
        if any(part.startswith(".") or part == "tmp" for part in place.parts):
            continue
        text = re.sub(r"```.*?```|`[^`\n]*`", "", page.read_text(encoding="utf-8"), flags=re.S)
        for link in re.findall(r"\]\(\s*<?([^)\s>]+)", text):
            path = link.split("#")[0]
            if not path or re.match(r"[a-z][a-z0-9+.-]*:", link, re.I):
                continue  # a jump within the page, or a web address
            target = (page.parent / path).resolve()
            if root not in [target, *target.parents]:
                problems.append(f"{place}: link '{link}' leaves the skill folder")
            elif not target.exists():
                problems.append(f"{place}: link '{link}' is broken")
    return problems


def validate(folder):
    """Return a list of problems (empty means valid)."""
    root = Path(folder).resolve()
    skill = root / "SKILL.md"
    if not skill.is_file():
        return ["SKILL.md is missing"]
    lines = skill.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return ["SKILL.md must start with a header between two --- lines"]
    end = lines.index("---", 1)
    try:
        problems = check_fields(read_header(lines[1:end]), root.name)
    except ValueError as error:
        problems = [f"header {error}"]
    body = lines[end + 1:]
    if not any(line.strip() for line in body):
        problems.append("SKILL.md has no instructions after the header")
    if len(body) > MAX_BODY_LINES:
        problems.append(f"SKILL.md body is {len(body)} lines (limit {MAX_BODY_LINES})")
    try:
        presets.load(root / "platforms")
    except presets.BadPreset as problem:
        problems.append(str(problem))
    return problems + check_links(root)


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    problems = validate(folder)
    for problem in problems:
        print(f"[FAIL] {problem}")
    print("RESULT: INVALID" if problems else "RESULT: VALID")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
