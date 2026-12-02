# Profile text: template and check

Issue #454. The author writes the Instagram profile Name, Bio and Links himself
(`docs/decisions.md`, 2026-12-01, #253: "Profile name, bio and links he writes himself"). Profile-level
text must not describe a single notebook (same entry). This page documents where he puts that text
and the tool that checks it fits the platform before he pastes it. No tool writes, rewrites, suggests
or scores the wording, and nothing here posts or edits the account.

## The template

`release/profile/profile.template.json` (schema `versforms.profile.v1`) holds the fields, each as
`{"_doc": ..., "value": ...}`; `_doc` says where the value appears on Instagram and its limit.

| Field | `value` | Where it is used |
|---|---|---|
| `name` | text or `null` | Edit profile → Name: the display name above the bio, also searched |
| `username` | `"vers.forms"` (already decided, `docs/decisions.md` 2026-11-05) | Edit profile → Username: the handle |
| `bio` | text or `null` | Edit profile → Bio: the text under the name |
| `links` | a list of `{"url": ..., "label": ...}` (`label` text or `null`) | Edit profile → Links: up to five external links with an optional title |

There is no `category` field: Instagram offers a profile category only on professional (business
or creator) accounts, not on a personal account (secondary sources only, e.g. Instagram's
professional-account guides as summarised by third parties). If the account becomes a professional
account, a field can be added then.

To start: copy the template to `release/profile/profile.json`, fill the values in and set
`is_template` to `false`. The file is not git-ignored: the profile text is public on Instagram once
posted, and committing it lets `tools/check.py` keep checking it. It must still pass the
public-content guard (below).

## The check

```
python3 tools/profile_check.py                 # release/profile/profile.json
python3 tools/profile_check.py FILE            # another file of the same schema
python3 tools/profile_check.py --json OUT      # also write the report as JSON
```

Without `release/profile/profile.json` it prints `no profile text yet` and exits 0. Otherwise it
prints one line per check, `<check> PASS|FAIL|EMPTY  <fact>`, then `profile: pass|fail`. A value left
`null` is `EMPTY`, never a failure. Exit status: 0 no breach, 1 a limit breach or a guard finding,
2 the file cannot be read or is not the schema (an unknown field, a value of the wrong type).

| Check | Fails when |
|---|---|
| `name` | over 30 characters |
| `username` | over 30 characters, or a character other than letters, numbers, periods and underscores |
| `bio` | over 150 characters (spaces and line breaks count) |
| `links` | more than 5 links |
| `link N` | the URL is not a well-formed `http(s)` address with a host (format only; nothing is fetched). A passing link is reported as the link-in-bio index `https://versforms.pages.dev/links/` (`tools/short_links.py`), an address on the public site, or an address he entered; the label's length is reported, not limited (no source states a limit) |
| `guard` | a `tools/public_guard.py` text rule finds something on a line of the file: a local filesystem path, a private-metadata field (`match_witnesses.FORBIDDEN_PUBLIC_KEYS`), a line of an unreleased or flagged piece, or a personal name outside the recorded credit. Findings name the line and rule, never the text |

Lengths are counted in UTF-16 code units, as a phone's text field counts them: an emoji outside the
Basic Multilingual Plane counts 2. That count is never less than the number of code points; where
the two differ, both are reported.

## Limits and their sources

The facsimile limits (`docs/facsimile.md`, "Platform limits") say where each figure comes from;
these do the same. "Primary" is Meta's own documentation; "secondary" means no Meta page stating
the figure was found, only third-party sources. Checked 2026-12-02.

| Limit | Value | Source | Kind |
|---|---:|---|---|
| Links | 5 | Meta Help Center, "How to add a link page to your Instagram bio with Meta One" (https://www.meta.com/help/subscriptions/29142271265407659/): without a subscription, up to 5 links in the bio; more only with Meta One. Read through the search index; the page body did not load for a direct fetch. Launch reported by TechCrunch, 2023-04-18 | primary |
| Bio | 150 characters | Buffer, "The Science Behind the Best Instagram Bios"; Later, "Instagram bio"; both attribute the figure to Instagram's Help Center, whose page was not retrieved | secondary |
| Name | 30 characters | Bitly, "Instagram Character Limits for Every Part of Your Profile"; NapoleonCat, "Instagram character limit" | secondary |
| Username | 30 characters; letters, numbers, periods, underscores | the same two sources | secondary |
| Link URL | a well-formed `http(s)` address | the repository's own rule (no Meta page states a format) | repository |

The figures live in `tools/profile_check.py` `LIMITS`, each marked with its kind. Issue #453 checks
the facsimile limits against Meta's documentation (`docs/facsimile.md`, "Sources for the limits"); when a primary source is found for one of these,
update the table and `LIMITS` together.

## In the gate and the Studio

- `python3 tools/check.py` runs the check and prints `profile: N problem(s)`; it fails only on a
  limit breach, a guard finding or an unreadable file. With no file it prints
  `profile: 0 problem(s) (no profile text yet)`.
- The Studio's Waiting tab lists "Profile Name, Bio and Links" (from the decision in
  `docs/decisions.md`, `tools/author_waiting.py` `DECIDED_ASKS`) with a Copy command control for
  `python3 tools/profile_check.py`, this page and #253.

Tests: `tests/test_profile_check.py`.
