# README and ecosystem map drift (issue #625)

| | |
|---|---|
| Chat | Cloud worker session on issue #625 |
| Last activity | 2026-12-06 (America/New_York) |
| Repository | 4444J99/journal-handwritten-web |

## Produced
- README "Hosting": removed the claim that the repository is private and that GitHub Pages is the site. It now says the public site is `4444J99/versforms` on Cloudflare Pages, and that `pages.yml` is manual-only with a typed confirmation.
- README "Public and private": states which repositories are wired (`versforms`, `tool-notes-docs-capture`) and that `linguistic-atomization-framework` has a contract only, as in `docs/ecosystem.md`. `docs/ecosystem.md` was the correct side and is unchanged.
- `tests/test_readme_ecosystem.py`: fails when a repository named in the README section is missing from the ecosystem table, when a wired repository is not named in the section, or when a stated private/public status differs.

## Author decisions
- None stated in this session.

## Plan / next steps
- Suggestion: none. The choice of next area among the three proposed in #206 remains the author's.

## Status
- Done; gate `python3 tools/check.py` run before committing.
