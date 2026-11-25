"""T158 (automated part): Constitution III rules for templates, CSS and JS (quickstart X.8)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = list((ROOT / "templates").rglob("*.html"))
CSS = [p for p in (ROOT / "static" / "css").rglob("*.css")]
JS = list((ROOT / "static" / "js").rglob("*.js"))


def test_no_inline_styles_scripts_or_handlers():
    offenders = []
    for path in TEMPLATES:
        text = path.read_text()
        if re.search(r'\sstyle="', text):
            offenders.append((path.name, "style"))
        if re.search(r"\son[a-z]+\s*=", text):
            offenders.append((path.name, "handler"))
        for match in re.finditer(r"<script(?![^>]*\bsrc=)[^>]*>", text):
            offenders.append((path.name, match.group(0)))
    assert offenders == []


def test_css_rules():
    offenders = []
    for path in CSS:
        text = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
        if "!important" in text:
            offenders.append((path.name, "!important"))
        selectors = re.findall(r"([^{}]+)\{", text)
        if any(re.search(r"(^|[\s,>+~])#[A-Za-z]", s) for s in selectors):
            offenders.append((path.name, "id selector"))
        if path.name != "tokens.css" and re.search(r"#[0-9a-fA-F]{3,8}\b", text):
            offenders.append((path.name, "hex colour"))
    assert offenders == []


def test_js_uses_api_helper_for_fetch():
    for path in JS:
        if path.name == "api.js":
            continue
        assert "fetch(" not in path.read_text(), path.name


def test_every_page_extends_base():
    for path in TEMPLATES:
        rel = path.relative_to(ROOT / "templates").as_posix()
        if (
            rel == "base.html"
            or rel.startswith("includes/")
            or "/includes/" in rel
            or path.name.startswith("_")
        ):
            continue
        text = path.read_text()
        if "{% extends" in text:
            assert '{% extends "base.html" %}' in text, rel
