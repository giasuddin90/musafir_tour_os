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
        if path.name != "tokens.css" and re.search(r"\b(rgba?|hsla?)\(", text):
            offenders.append((path.name, "rgb/hsl colour"))
    assert offenders == []


# Core brand tokens as written in CLAUDE.md ("Brand guideline"). Change both together.
BRAND_TOKENS = {
    "--mf-accent": "#f47b20",
    "--mf-accent-hover": "#e06d15",
    "--mf-accent-ink": "#c75a0b",
    "--mf-orange-ink": "#9a4706",
    "--mf-on-accent": "#17181c",
    "--mf-ink": "#17181c",
    "--mf-ink-2": "#4a4d57",
    "--mf-ink-3": "#8a8e99",
    "--mf-bg": "#f6f4f0",
    "--mf-surface": "#ffffff",
    "--mf-sidebar-bg": "#17181c",
    "--mf-success": "#1f7a5c",
    "--mf-danger": "#a8301f",
    "--mf-info": "#2a5fa8",
    "--mf-warning": "#6e5300",
}


def test_brand_tokens_match_guideline():
    """The core colours in tokens.css match the brand guideline in CLAUDE.md."""
    tokens = dict(
        re.findall(r"(--mf-[\w-]+):\s*([^;]+);", (ROOT / "static/css/tokens.css").read_text())
    )
    actual = {name: tokens.get(name, "").strip().lower() for name in BRAND_TOKENS}
    assert actual == BRAND_TOKENS


def _rem(value: str) -> float:
    return float(value.strip().removesuffix("rem"))


def test_mobile_sizes_meet_guideline():
    """Mobile first: 16px body and inputs, 44px controls; desktop sizes only from 576px up."""
    text = (ROOT / "static/css/tokens.css").read_text()
    base, _, rest = text.partition("@media (min-width: 576px)")
    mobile = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", base))
    desktop = dict(re.findall(r"(--[\w-]+):\s*([^;]+);", rest))
    assert _rem(mobile["--bs-body-font-size"]) >= 1
    assert _rem(mobile["--mf-input-font-size"]) >= 1
    assert _rem(mobile["--mf-input-font-size-sm"]) >= 1
    for name in ("--mf-control-height", "--mf-control-height-sm", "--mf-control-height-lg"):
        assert _rem(mobile[name]) >= 2.75, name
    assert _rem(desktop["--bs-body-font-size"]) == 0.875
    assert _rem(desktop["--mf-control-height"]) == 2.5
    # The shared CSS reads the tokens instead of fixing its own sizes.
    css = (ROOT / "static/css/base.css").read_text() + (
        ROOT / "static/css/components.css"
    ).read_text()
    assert "font-size: var(--bs-body-font-size)" in css
    assert "font-size: var(--mf-input-font-size)" in css
    assert "font-size: var(--mf-input-font-size-sm)" in css


def test_brand_assets_exist():
    """Every logo, favicon and font the guideline names is in static/, and templates only link real ones."""
    for rel in (
        "logo/musafir-logo-colour.jpg",
        "logo/musafir-logo.png",
        "logo/musafir-logo-dark.png",
        "img/musafir-emblem-dark.png",
        "img/favicon.png",
        "vendor/fonts/instrument-sans-latin-var.woff2",
        "vendor/fonts/geist-mono-latin-var.woff2",
    ):
        assert (ROOT / "static" / rel).is_file(), rel
    for path in TEMPLATES:
        for rel in re.findall(r"\{% static '((?:img|logo)/[^']+)' %\}", path.read_text()):
            assert (ROOT / "static" / rel).is_file(), (path.name, rel)


def test_only_brand_fonts():
    """No font family other than the two brand fonts is declared or loaded from outside."""
    for path in CSS + TEMPLATES:
        text = path.read_text()
        assert "fonts.googleapis" not in text and "fonts.gstatic" not in text, path.name
        for family in re.findall(r"font-family:\s*\"([^\"]+)\"", text):
            assert family in {"Instrument Sans", "Geist Mono"}, (path.name, family)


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


# The type ramp in tokens.css (CLAUDE.md "Typography"). Pages pick a step, never their own size.
TYPE_RAMP = {
    "--mf-text-2xs": "0.6875rem",
    "--mf-text-xs": "0.75rem",
    "--mf-text-sm": "0.8125rem",
    "--mf-text-base": "0.875rem",
    "--mf-text-md": "1rem",
    "--mf-text-lg": "1.125rem",
    "--mf-text-xl": "1.25rem",
    "--mf-text-2xl": "1.5rem",
    "--mf-text-3xl": "1.75rem",
    "--mf-text-4xl": "2.25rem",
}
# SVG text in the sign-in hero is sized in the drawing's own units, not the page's.
SVG_TEXT_SELECTORS = {".auth-route__code", ".auth-route__city"}


def _declarations(prop: str) -> list[tuple[str, str, str]]:
    """Every `prop: value` in the CSS outside tokens.css, as (file, selector, value)."""
    found = []
    for path in CSS:
        if path.name == "tokens.css":
            continue
        text = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
            for value in re.findall(rf"(?<![\w-]){prop}:\s*([^;]+);", body):
                found.append((path.name, selector.strip(), value.strip()))
    return found


def test_type_ramp_tokens():
    """tokens.css defines the type ramp, line heights, motion and layer tokens."""
    tokens = dict(
        re.findall(r"(--mf-[\w-]+):\s*([^;]+);", (ROOT / "static/css/tokens.css").read_text())
    )
    assert {name: tokens.get(name) for name in TYPE_RAMP} == TYPE_RAMP
    for name in (
        "--mf-text-display",
        "--mf-leading-none",
        "--mf-leading-tight",
        "--mf-leading-snug",
        "--mf-leading-normal",
        "--mf-duration-fast",
        "--mf-duration",
        "--mf-duration-slow",
        "--mf-ease",
        "--mf-z-topbar",
        "--mf-z-sticky",
        "--mf-z-skip-link",
    ):
        assert name in tokens, name


def test_css_uses_type_motion_and_layer_tokens():
    """Font sizes, line heights, transitions and z-index read tokens instead of raw values."""
    offenders = []
    for name, selector, value in _declarations("font-size"):
        if selector in SVG_TEXT_SELECTORS or value in {"inherit", "0"}:
            continue
        if not value.startswith("var(--"):
            offenders.append((name, selector, "font-size", value))
    for name, selector, value in _declarations("line-height"):
        if not value.startswith("var(--"):
            offenders.append((name, selector, "line-height", value))
    for name, selector, value in _declarations("transition"):
        if value != "none" and re.search(r"\d(m?s)\b", value):
            offenders.append((name, selector, "transition", value))
    for name, selector, value in _declarations("z-index"):
        if value != "-1" and not value.startswith("var(--"):
            offenders.append((name, selector, "z-index", value))
    assert offenders == []
