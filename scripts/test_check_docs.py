"""Tests for scripts/check_docs.py (run: python3 -m unittest scripts/test_check_docs.py)."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_docs import check, slug  # noqa: E402

README_OK = (
    "# Project\n\nNeeds Docker with Compose, make, Python 3 and free ports 8000 and 8080.\n"
)


class DocsCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.write("README.md", README_OK)
        self.versions("0.1.0.dev0", "0.1.0.dev0", "0.1.0-dev.0")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def blob(self, rel: str, size: int) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\0" * size)

    def versions(self, agent: str, backend: str, frontend: str) -> None:
        self.write("agent/pyproject.toml", f'[project]\nname = "a"\nversion = "{agent}"\n')
        self.write("backend/pyproject.toml", f'[project]\nname = "b"\nversion = "{backend}"\n')
        self.write("frontend/package.json", f'{{"name": "f", "version": "{frontend}"}}\n')

    def test_clean_repository_passes(self) -> None:
        self.write("docs/a.md", "# A\n\nSee [the readme](../README.md#project).\n")
        self.assertEqual(check(self.root), [])

    def test_reports_missing_file(self) -> None:
        self.write("docs/a.md", "# A\n\n[gone](missing.md)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("docs/a.md", problems[0])
        self.assertIn("missing.md", problems[0])

    def test_reports_missing_anchor(self) -> None:
        self.write("docs/a.md", "# A\n\n## Real heading\n\n[x](#real-heading) [y](#nope)\n")
        self.write("docs/b.md", "# B\n\n[z](a.md#not-there)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("#nope" in p for p in problems))
        self.assertTrue(any("a.md#not-there" in p for p in problems))

    def test_slug_rules_match_github(self) -> None:
        self.assertEqual(slug("Run the demo (5 min)"), "run-the-demo-5-min")
        self.assertEqual(slug("1. Start"), "1-start")
        self.assertEqual(slug("Quality: accessibility and performance"),
                         "quality-accessibility-and-performance")
        self.assertEqual(slug("`make check` and CI"), "make-check-and-ci")

    def test_duplicate_headings_get_numbered_anchors(self) -> None:
        self.write("docs/a.md", "# A\n\n## Notes\n\n## Notes\n\n[x](#notes-1) [y](#notes-2)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("#notes-2", problems[0])

    def test_links_inside_code_blocks_are_ignored(self) -> None:
        self.write("docs/a.md", "# A\n\n```md\n[x](missing.md)\n```\n\n`[y](gone.md)`\n")
        self.assertEqual(check(self.root), [])

    def test_reports_orphan_and_oversized_image(self) -> None:
        self.blob("docs/images/used.png", 500_000)
        self.blob("docs/images/orphan.png", 10)
        self.blob("docs/images/demo.gif", 2_000_000)
        self.write("README.md", README_OK + "\n![Used](docs/images/used.png)\n"
                   '<img src="docs/images/demo.gif" alt="Demo">\n')
        problems = check(self.root)
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("orphan.png" in p and "not used" in p for p in problems))
        self.assertTrue(any("used.png" in p and "400" in p for p in problems))

    def test_reports_oversized_gif(self) -> None:
        self.blob("docs/images/demo.gif", 2_600_000)
        self.write("README.md", README_OK + "\n![Demo](docs/images/demo.gif)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("demo.gif", problems[0])

    def test_reports_version_mismatch(self) -> None:
        self.versions("0.1.0", "0.1.0", "0.1.0-dev.0")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("version", problems[0])

    def test_changelog_must_match_release_version(self) -> None:
        self.versions("0.1.0", "0.1.0", "0.1.0")
        self.write("CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n## [0.0.9] - 2026-01-01\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("CHANGELOG", problems[0])
        self.write("CHANGELOG.md", "# Changelog\n\n## [0.1.0] - 2026-12-14\n")
        self.assertEqual(check(self.root), [])

    def test_changelog_not_checked_during_development(self) -> None:
        self.write("CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n## [0.0.9] - 2026-01-01\n")
        self.assertEqual(check(self.root), [])

    def test_readme_must_name_the_prerequisites(self) -> None:
        self.write("README.md", "# Project\n\nNeeds Docker.\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("Python 3", problems[0])
        self.assertIn("8080", problems[0])

    def test_ignores_external_links(self) -> None:
        self.write("docs/a.md", "# A\n\n[w](https://example.com/x.md) [m](mailto:a@b.c)\n")
        self.assertEqual(check(self.root), [])

    def test_skips_documents_git_ignores(self) -> None:
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".git/info/exclude").write_text("docs/private/\n")
        self.write("docs/private/notes.md", "# Notes\n\n[broken](nowhere.md)\n")
        self.write("docs/a.md", "# A\n\n[broken](gone.md)\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("gone.md", problems[0])

    def test_indented_and_long_fences_are_ignored(self) -> None:
        self.write(
            "docs/a.md",
            "# A\n\n- item\n\n  ```sh\n  [x](missing.md)\n  ```\n\n````md\n[y](gone.md)\n````\n",
        )
        self.assertEqual(check(self.root), [])

    def test_badge_links_and_single_quoted_titles_are_checked(self) -> None:
        self.blob("docs/images/b.png", 10)
        self.write(
            "README.md",
            README_OK + "\n[![badge](docs/images/b.png)](docs/missing.md)\n[t](docs/gone.md 'title')\n",
        )
        problems = check(self.root)
        self.assertEqual(len(problems), 2)
        self.assertTrue(any("docs/missing.md" in p for p in problems))
        self.assertTrue(any("docs/gone.md" in p for p in problems))

    def test_percent_encoded_paths_resolve(self) -> None:
        self.write("docs/my notes.md", "# Notes\n")
        self.write("docs/a.md", "# A\n\n[n](my%20notes.md)\n")
        self.assertEqual(check(self.root), [])

    def test_heading_with_a_link_uses_the_link_text(self) -> None:
        self.assertEqual(slug("Links to [ADR-0001](adr/0001.md)"), "links-to-adr-0001")

    def test_prerequisites_match_whole_words(self) -> None:
        self.write("README.md", "# P\n\nDocker Compose, a Makefile, Python 3, ports 18000 and 8080.\n")
        problems = check(self.root)
        self.assertEqual(len(problems), 1)
        self.assertIn("make", problems[0])
        self.assertIn("8000", problems[0])


if __name__ == "__main__":
    unittest.main()
