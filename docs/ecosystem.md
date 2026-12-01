# Related repositories and their seams

Technical document. Issue #206: the author named nine `4444J99` repositories he sees interacting
with this one ("there could be more"). This page records, for each, what actually connects it to
**this** repository today: a file here that writes for it, reads from it, or names it. It is built
from this repository's own code and documents only. Nothing here describes the other repositories'
internals, and nothing here changes them.

Kinds of seam:

- **wired**: code in this repository produces or consumes that repository's data today.
- **contract**: this repository defines the exchange format, but the other side is not built or not connected.
- **none**: no file here reads, writes or names it, so any interaction would happen elsewhere.

`tests/test_ecosystem_doc.py` fails when a path cited below no longer exists, or when a named
repository drops out of this page.

## The nine the author named

| Repository | Seam | Direction | Where, in this repository |
|---|---|---|---|
| `4444J99/journal-handwritten-web` | this repository | — | source of record: scans, transcription (`source/canonical.json`), Studio (`studio/`, `studio-cf/`), release tools (`tools/`) |
| `4444J99/versforms` | **wired** | out | `tools/build_public.py` builds the public site from the pieces listed in `release/public.json`. Only that list leaves this repository (README, "Public and private"). The feed and sitemap come from `tools/feeds.py` in the same build. |
| `4444J99/linguistic-atomization-framework` (LingFrame) | **contract** | out, then back | `tools/linguistic_packet.py` exports an exact-source packet and verifies returned spans (`docs/linguistic-packet.md`). The LingFrame side that reads a packet and returns source offsets is not built. |
| `4444J99/discourse-of-course` | **none** | — | The nearest seam is the discourse track, `tools/discourse.py` (`docs/discourse.md`, #269). It accepts declared critical or poetic methods, but none is declared and it does not reference this repository. |
| `4444J99/narratological-algorithmic-lenses` | **none** | — | named only in chat records and research reports |
| `4444J99/atomic-substrata` | **none** | — | named only in chat records |
| `4444J99/chaucer` | **none** | — | named only in chat records |
| `4444J99/chaucer-canterbury` | **none** | — | named only in chat records |
| `4444J99/hand-script` | **none** | — | The script work here (`docs/t10-script-realizations.md`, `tools/script_realizations.py`) is self-contained and imports nothing from it. |

## Others with a seam here

| Repository | Seam | Direction | Where, in this repository |
|---|---|---|---|
| `4444J99/tool-notes-docs-capture` (private) | **wired** | in | Device capture of Photos, Notes and OCR runs only there. `tools/match_witnesses.py` reads its exports from outside every repository and writes only public-safe metadata, the witness links and the chronology under source/ (README, "Public and private"). Neither file exists yet because the harvest has not run (#207). |
| the scan-origin repository | **wired**, historical | in | The original notebook scans were copied from it once. Their provenance is in `docs/handoff-2026-11-05.md`, and nothing reads from it at build time. This page does not repeat its name (#4). |

The chat in #206 also lists repositories for audio and voice, schemas and governance, and publishing.
None of them is read, written or named by any file here outside chat records and research reports.
For audio, the nearest seams are `audio_build/render.py` and `tools/poem_audio.py`
(`docs/audio/README.md`).

## Status

Of the named repositories, one is wired outward (`versforms`) and one has a contract waiting on its
other side (LingFrame); the rest have no seam here. Choosing which seam to build next is the
author's call. The chat closed by offering schema contracts, a consolidation of the two Chaucer
repositories with `hand-script`, or connecting the audio repositories to the variorum, and he has
chosen none of them.
