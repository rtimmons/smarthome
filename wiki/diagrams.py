"""Build reviewed Mermaid sources into passive, local SVG images."""
from collections import Counter
import os
from pathlib import Path
import re
from xml.etree import ElementTree

import mmdr

RENDERER = {"wiki/diagrams.py", "wiki/pyproject.toml", "wiki/uv.lock"}
MARKER = re.compile(r"^!\[([^\]\n]+)\]\(wiki-diagram:([a-z][a-z0-9-]*)\)$", re.M)
# Keep compact sequence diagrams legible on a phone. Sources cannot override settings.
SETTINGS = """---
config:
  sequence:
    width: 86
    actorMargin: 37
    diagramMarginX: 8
    height: 42
---
"""


# Merman's state HTML labels use nested SVG viewports sized with estimated text
# metrics. Use native SVG text with room for the browser's fallback glyphs.
STATE_SETTINGS = """---
config:
  htmlLabels: false
  fontFamily: "Arial, sans-serif"
  themeVariables:
    fontSize: 13px
---
"""


def inputs(component, known, root):
    """Require exact, Git-visible references even when a watch glob also matches them."""
    paths = set()
    declarations = component.get("diagrams", [])
    if not isinstance(declarations, list):
        raise ValueError(f"{component['id']}: diagrams must be a list")
    for item in declarations:
        if not isinstance(item, dict):
            raise ValueError(f"{component['id']}: invalid diagram declaration")
        key = item.get("id")
        if (not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", key)
                or item.get("page") not in component["pages"]):
            raise ValueError(f"{component['id']}: invalid diagram id or guide owner for {key}")
        if not isinstance(item.get("sources"), list) or not item["sources"]:
            raise ValueError(f"{key}: specify canonical sources")
        for path in [f"wiki/diagrams/{key}.mmd", *item["sources"]]:
            if (not isinstance(path, str) or path not in known or not (root / path).is_file()
                    or (root / path).is_symlink()):
                raise ValueError(f"{key}: missing, ignored or unsafe diagram source {path}")
            paths.add(path)
        paths.update(RENDERER)
    return paths


def check_catalog(components, root):
    owners = {}
    for component in components:
        for item in component.get("diagrams", []):
            key = item["id"]
            if key in owners:
                raise ValueError(f"Duplicate diagram id: {key}")
            owners[key] = item["page"]
    files = {p.stem for p in (root / "wiki/diagrams").glob("*.mmd")}
    if files != owners.keys():
        raise ValueError(f"Diagram coverage differs: {sorted(files ^ owners.keys())}")
    for component in components:
        for page in component["pages"]:
            body = (root / page).read_text()
            markers = MARKER.findall(body)
            if "wiki-diagram:" in MARKER.sub("", body) or any(not alt.strip() for alt, _ in markers):
                raise ValueError(f"{page}: use a standalone diagram with alternative text")
            expected = Counter(key for key, owner in owners.items() if page == owner)
            found = Counter(key for _, key in markers)
            if found != expected:
                raise ValueError(f"{page}: expected diagrams {dict(expected)}, found {dict(found)}")


def embed(body, destination):
    def image(match):
        alt, key = match.groups()
        asset = os.path.relpath(f"assets/diagrams/{key}.svg", Path(destination).parent)
        label = key.replace("-", " ")
        return (f"![{alt}]({asset}){{.wiki-diagram #diagram-{key}}}\n\n"
                f'[Open full-size diagram]({asset}){{.wiki-diagram-link aria-label="Open full-size {label} diagram"}}')
    return MARKER.sub(image, body)


# Permit the renderer's geometric primitives, label groups and local arrow markers.
ELEMENTS = {"svg", "g", "defs", "marker", "symbol", "use", "text", "tspan", "style",
            "rect", "circle", "ellipse", "polygon", "polyline", "line", "path",
            "filter", "feDropShadow", "title", "desc"}
SVG = "{http://www.w3.org/2000/svg}"


def validate_svg(svg, key):
    if "<!" in svg or "<?" in svg:
        raise ValueError(f"{key}: unsupported SVG declaration")
    try:
        document = ElementTree.fromstring(svg)
    except ElementTree.ParseError as error:
        raise ValueError(f"{key}: invalid SVG: {error}") from error
    if document.tag != SVG + "svg" or not any("".join(n.itertext()).strip() for n in document.iter(SVG + "text")):
        raise ValueError(f"{key}: expected a labeled SVG")
    for node in document.iter():
        if not node.tag.startswith(SVG) or node.tag[len(SVG):] not in ELEMENTS:
            raise ValueError(f"{key}: unsupported SVG element {node.tag}")
        for attr, value in node.attrib.items():
            name = attr.rsplit("}", 1)[-1].lower()
            if name.startswith("on") or name in {"src", "base"} or (
                    name == "href" and not re.fullmatch(r"#[\w.-]+", value)):
                raise ValueError(f"{key}: forbidden SVG attribute {name}")
        content = " ".join([*node.attrib.values(), node.text or ""])
        # Reject CSS escapes, imports, comments and URLs other than local fragments.
        if re.search(r"[@\\]|/\*|(?:https?|javascript|data):|//|"
                     r"(?:image-set|image|src)\s*\(|url\s*\((?!#[\w.-]+\))", content, re.I):
            raise ValueError(f"{key}: external or active SVG content")


def render(source, key):
    source = source.strip()
    if not re.match(r"^(?:flowchart (?:TD|TB|LR|RL|BT)|sequenceDiagram|stateDiagram-v2)\n", source):
        raise ValueError(f"{key}: expected a flowchart, sequenceDiagram or stateDiagram-v2")
    if re.search(r"[<@;\\]|%%|(?:https?|javascript|data):|//|\burl\s*\(|"
                 r"^\s*(?:click|link|links|classDef|class|style|linkStyle|callback)\b", source, re.I | re.M):
        raise ValueError(f"{key}: external or active Mermaid content")
    settings = STATE_SETTINGS if source.startswith("stateDiagram-v2\n") else SETTINGS
    try:
        svg = mmdr.render(settings + source, backend="merman").svg()
    except ValueError as error:
        raise ValueError(f"{key}: {error}") from error
    validate_svg(svg, key)
    return svg
