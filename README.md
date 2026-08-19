# frontmatter-lint

Dependency-free Markdown frontmatter linter for notes, docs, and small static sites.

`frontmatter-lint` scans Markdown files, validates the opening YAML-style frontmatter block, and reports common metadata problems without requiring PyYAML or any third-party package.

## Why

Markdown vaults and docs repos often depend on consistent metadata (`title`, `created`, `tags`, `status`, etc.), but heavy site generators are overkill for a quick CI check. This tool is intentionally small enough to drop into any Python 3.9+ repo.

## Checks

- Missing frontmatter when required
- Unterminated frontmatter blocks
- Malformed key/value lines
- Duplicate keys
- Missing required keys
- Empty values for selected keys
- ISO date validation for configured date keys
- Tags must be a list (`[a, b]`) or comma-separated/string value
- Optional JSON output for automation

## Install

No install is required:

```bash
python3 frontmatter_lint.py path/to/notes
```

Or make it executable:

```bash
chmod +x frontmatter_lint.py
./frontmatter_lint.py . --required title --required created --date-key created
```

## Usage

```bash
# Lint all markdown files under the current directory
python3 frontmatter_lint.py .

# Require keys and validate dates
python3 frontmatter_lint.py docs --required title --required status --date-key created --date-key updated

# Emit machine-readable results
python3 frontmatter_lint.py notes --format json

# Allow files without frontmatter, but lint it when present
python3 frontmatter_lint.py . --allow-missing
```

Exit code is `0` when no issues are found and `1` otherwise.

## Example

```markdown
---
title: Useful Note
created: 2026-04-25
tags: [docs, notes]
---

# Useful Note
```
