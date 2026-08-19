import tempfile
import unittest
from pathlib import Path

import frontmatter_lint as fl


class FrontmatterLintTests(unittest.TestCase):
    def lint_text(self, text, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "note.md"
            path.write_text(text, encoding="utf-8")
            defaults = {
                "allow_missing": False,
                "required": ["title", "created"],
                "non_empty": ["title"],
                "date_key": ["created", "updated"],
                "tags_key": ["tags"],
            }
            defaults.update(kwargs)
            args = type("Args", (), defaults)()
            return fl.lint_file(path, args)

    def test_valid_frontmatter(self):
        issues = self.lint_text("---\ntitle: Note\ncreated: 2026-04-25\ntags: [one, two]\n---\n# Note\n")
        self.assertEqual([], issues)

    def test_missing_frontmatter(self):
        issues = self.lint_text("# Note\n")
        self.assertEqual("missing-frontmatter", issues[0].code)

    def test_allow_missing_frontmatter(self):
        issues = self.lint_text("# Note\n", allow_missing=True)
        self.assertEqual([], issues)

    def test_unterminated_frontmatter(self):
        issues = self.lint_text("---\ntitle: Note\n")
        self.assertEqual("unterminated-frontmatter", issues[0].code)

    def test_duplicate_key(self):
        issues = self.lint_text("---\ntitle: One\ntitle: Two\ncreated: 2026-04-25\n---\n")
        self.assertTrue(any(issue.code == "duplicate-key" for issue in issues))

    def test_bad_date(self):
        issues = self.lint_text("---\ntitle: Note\ncreated: 2026-99-99\n---\n")
        self.assertTrue(any(issue.code == "bad-date" for issue in issues))

    def test_inline_comments_do_not_break_scalar_validation(self):
        issues = self.lint_text(
            "---\n"
            "title: Note # imported from old docs\n"
            "created: 2026-04-25 # migration date\n"
            "tags: [one, two] # required by publisher\n"
            "---\n"
        )
        self.assertEqual([], issues)

    def test_inline_comments_do_not_hide_empty_values(self):
        issues = self.lint_text("---\ntitle: \"\" # TODO\ncreated: 2026-04-25\n---\n")
        self.assertTrue(any(issue.code == "empty-value" for issue in issues))

    def test_hash_inside_quotes_is_preserved(self):
        issues = self.lint_text("---\ntitle: \"Release #1\"\ncreated: 2026-04-25\n---\n")
        self.assertFalse(any(issue.code == "empty-value" for issue in issues))

    def test_hash_embedded_in_unquoted_value_is_preserved(self):
        self.assertEqual("release#1", fl.strip_quotes("release#1"))

    def test_block_style_tags_are_valid(self):
        issues = self.lint_text(
            "---\n"
            "title: Note\n"
            "created: 2026-04-25\n"
            "tags:\n"
            "  - one\n"
            "  - two\n"
            "---\n"
        )
        self.assertFalse(any(issue.code == "bad-tags" for issue in issues))

    def test_empty_block_style_tags_are_invalid(self):
        issues = self.lint_text(
            "---\n"
            "title: Note\n"
            "created: 2026-04-25\n"
            "tags:\n"
            "---\n"
        )
        self.assertTrue(any(issue.code == "bad-tags" for issue in issues))

    def test_block_list_without_key_is_malformed(self):
        issues = self.lint_text(
            "---\n"
            "title: Note\n"
            "  - orphan\n"
            "created: 2026-04-25\n"
            "tags: [one]\n"
            "---\n"
        )
        self.assertTrue(any(issue.code == "malformed-line" for issue in issues))

    def test_json_shape(self):
        issue = fl.Issue("a.md", 1, "code", "message")
        self.assertEqual(issue.path, "a.md")


if __name__ == "__main__":
    unittest.main()
