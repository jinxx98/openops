"""Check the public documentation: links, anchors, images and version numbers.

Usage: python3 scripts/check_docs.py [repository root]
Exits 1 and prints one line per problem. Standard library only.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

IMAGE_DIR = Path("docs/images")
MAX_IMAGE_BYTES = 400_000
MAX_ANIMATION_BYTES = 2_500_000
# Review Focus: the README must tell a newcomer everything the demo needs.
README_PREREQUISITES = ("Docker", "Compose", "make", "Python 3", "8000", "8080")

# A fenced block, possibly indented under a list item, opened by three or more ` or ~.
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[`~]*[ \t]*$", re.M | re.S)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
# Any `](target)`, so a badge `[![alt](image)](target)` yields both targets.
_MD_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
_HTML_SRC = re.compile(r"<(?:img|source|a)\b[^>]*?\b(?:src|href)=\"([^\"]+)\"", re.I)
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)
_PY_VERSION = re.compile(r'^version\s*=\s*"([^"]+)"', re.M)
_CHANGELOG_RELEASE = re.compile(r"^## \[(\d+\.\d+\.\d+)\]", re.M)


def slug(heading: str) -> str:
    """GitHub's anchor for a heading (before duplicate numbering)."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # a link counts as its text
    text = text.strip().lower().replace("`", "")
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def doc_files(root: Path) -> list[Path]:
    """README, CHANGELOG and docs/**/*.md; in a git checkout, only files git does not ignore."""
    files = [root / "README.md", root / "CHANGELOG.md"]
    docs = root / "docs"
    if docs.is_dir():
        files += sorted(docs.rglob("*.md"))
    files = [f for f in files if f.is_file()]
    if (root / ".git").exists():
        listed = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z", "--", "*.md"],
            capture_output=True,
            check=True,
        ).stdout.decode()
        kept = {(root / name).resolve() for name in listed.split("\0") if name}
        files = [f for f in files if f.resolve() in kept]
    return files


def _strip_code(text: str) -> str:
    return _INLINE_CODE.sub("", _FENCE.sub("", text))


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    result = set()
    for heading in _HEADING.findall(_FENCE.sub("", path.read_text())):
        base = slug(heading)
        count = seen.get(base, 0)
        seen[base] = count + 1
        result.add(base if count == 0 else f"{base}-{count}")
    return result


def _links(path: Path) -> list[str]:
    text = _strip_code(path.read_text())
    return _MD_LINK.findall(text) + _HTML_SRC.findall(text)


def _is_external(target: str) -> bool:
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I))


def check_links(root: Path) -> tuple[list[str], set[Path]]:
    problems: list[str] = []
    referenced: set[Path] = set()
    for doc in doc_files(root):
        rel_doc = doc.relative_to(root)
        for target in _links(doc):
            if _is_external(target):
                continue
            file_part, _, anchor = target.partition("#")
            file_part = unquote(file_part)
            dest = (doc.parent / file_part).resolve() if file_part else doc.resolve()
            if not dest.exists():
                problems.append(f"{rel_doc}: link to missing file {target}")
                continue
            referenced.add(dest)
            if anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                problems.append(f"{rel_doc}: link to missing heading {target}")
    return problems, referenced


def check_images(root: Path, referenced: set[Path]) -> list[str]:
    problems = []
    folder = root / IMAGE_DIR
    if not folder.is_dir():
        return problems
    for image in sorted(p for p in folder.iterdir() if p.is_file()):
        rel = image.relative_to(root)
        limit = MAX_ANIMATION_BYTES if image.suffix == ".gif" else MAX_IMAGE_BYTES
        size = image.stat().st_size
        if size > limit:
            problems.append(f"{rel}: {size // 1000} kB, over the {limit // 1000} kB limit")
        if image.resolve() not in referenced:
            problems.append(f"{rel}: not used by any document")
    return problems


def _normalise(version: str) -> tuple[str, bool]:
    """'0.1.0.dev0' (Python) and '0.1.0-dev.0' (npm) both become ('0.1.0', True)."""
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:\.dev\d+|-dev\.\d+)?", version)
    if not match:
        return version, False
    return match.group(1), match.group(0) != match.group(1)


def check_versions(root: Path) -> list[str]:
    found = {
        "agent": _PY_VERSION.search((root / "agent/pyproject.toml").read_text()),
        "backend": _PY_VERSION.search((root / "backend/pyproject.toml").read_text()),
    }
    raw = {name: m.group(1) if m else "?" for name, m in found.items()}
    raw["frontend"] = json.loads((root / "frontend/package.json").read_text())["version"]
    normalised = {name: _normalise(v) for name, v in raw.items()}
    if len(set(normalised.values())) > 1:
        listed = ", ".join(f"{name} {v}" for name, v in raw.items())
        return [f"package versions disagree: {listed}"]
    release, is_dev = next(iter(normalised.values()))
    changelog = root / "CHANGELOG.md"
    if is_dev or not changelog.is_file():
        return []
    newest = _CHANGELOG_RELEASE.search(changelog.read_text())
    if not newest or newest.group(1) != release:
        shown = newest.group(1) if newest else "none"
        return [f"CHANGELOG.md: newest release is {shown}, packages are {release}"]
    return []


def check_readme(root: Path) -> list[str]:
    text = (root / "README.md").read_text()
    missing = [
        term for term in README_PREREQUISITES if not re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text)
    ]
    if missing:
        return [f"README.md: prerequisites not mentioned: {', '.join(missing)}"]
    return []


def check(root: Path) -> list[str]:
    link_problems, referenced = check_links(root)
    return (
        link_problems
        + check_images(root, referenced)
        + check_versions(root)
        + check_readme(root)
    )


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    problems = check(root)
    for problem in problems:
        print(problem)
    if not problems:
        print(f"ok   docs: {len(doc_files(root))} files checked")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
