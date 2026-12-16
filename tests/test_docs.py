"""Public text must agree with the code and with the committed results.

A document can state the same fact twice, and a correction to one copy leaves
the other stale. These checks read the published files and compare the facts
they state with the facts the repository actually holds.
"""

import ast
import os
import re
import unittest

import sys

from support import REPO_ROOT

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def _read(*parts):
    with open(os.path.join(REPO_ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


class Documents(unittest.TestCase):

    def test_readme_diagram_matches_its_source(self):
        readme = _read("README.md")
        block = readme.split("```mermaid\n", 1)[1].split("```", 1)[0]
        self.assertEqual(block, _read("architecture", "components.mmd"))

    def test_readme_excerpt_rows_are_in_the_committed_summary(self):
        readme = _read("README.md")
        summary = _read("demo", "results", "summary.md")
        excerpt = readme.split("Excerpt from the committed", 1)[1].split("\n\n", 2)[1]
        for row in excerpt.splitlines():
            if row.startswith("| ") and not row.startswith("| ---") and not row.startswith("| scenario"):
                self.assertIn(row, summary)

    def test_readme_totals_match_the_committed_summary(self):
        summary = _read("demo", "results", "summary.md")
        totals = re.search(r"(\d+) PASS, (\d+) FAIL, (\d+) LIMITATION", summary).groups()
        self.assertIn(
            f"Full run: {totals[0]} PASS, {totals[1]} FAIL, {totals[2]} LIMITATION.", _read("README.md")
        )

    def test_test_method_count_in_coverage_document(self):
        count = 0
        for name in os.listdir(os.path.join(REPO_ROOT, "tests")):
            if name.startswith("test_") and name.endswith(".py"):
                tree = ast.parse(_read("tests", name))
                count += sum(
                    1 for node in ast.walk(tree)
                    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
                )
        self.assertIn(f"{count} test methods", _read("docs", "test-coverage.md"))

    def test_every_refusal_code_is_documented(self):
        from liveness_lab.errors import ALL_CODES
        contract = _read("docs", "contract.md")
        for code in ALL_CODES:
            self.assertIn(f"`{code}`", contract)

    def test_every_finding_code_is_documented(self):
        source = _read("liveness_lab", "evaluate.py")
        codes = re.findall(r'^([A-Z_]+) = "\1"$', source, re.M)
        table = _read("docs", "decision-table.md")
        self.assertEqual(len(codes), 17)
        for code in codes:
            self.assertIn(code, table)

    def test_no_web_address_outside_the_license(self):
        for folder, _dirs, files in os.walk(REPO_ROOT):
            if ".git" in folder.split(os.sep):
                continue
            for name in files:
                path = os.path.join(folder, name)
                if os.path.relpath(path, REPO_ROOT) == "LICENSE" or not name.endswith((".md", ".py", ".mmd", ".yml", ".json")):
                    continue
                with open(path, encoding="utf-8") as handle:
                    text = handle.read()
                self.assertNotRegex(text, "http" + "s?://", path)


if __name__ == "__main__":
    unittest.main()
