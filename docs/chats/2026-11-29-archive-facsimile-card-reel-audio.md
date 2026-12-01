# Archive model, facsimile gate, catalogue card, reel options, metadata audio and MIDI for vf-0001

| | |
|---|---|
| Chat | [issue #207](https://github.com/4444J99/journal-handwritten-web/issues/207) (claude.ai Code session, 2026-11-29, 07:36 to 16:26 America/New_York) |
| Last activity | 2026-11-29 (America/New_York) |
| Repository | `4444J99/journal-handwritten-web` |
| Basis of this record | issue body and both comments (build scripts), read 2026-12-01; the author's messages in the issue are verbatim, the assistant's replies are summarised there |
| Status | Decisions implemented as tooling on 2026-11-30 (see the records of that date); reel, audio and MIDI choices remain open for the author. Nothing was posted. |

## Produced
- Sample carousel posts for notebook page 1 (`diary1`, piece `p001`, catalogue number `vf-0001`), versions v1 to v6; a grid-crop test; a story frame; ten backdrop and shadow treatments; a flagged-pages sheet; a post packet (seven slides, caption, alt text, reel sketch, audio stack).
- Catalogue card for `vf-0001`: four domain cards (object, time, text, state), fixed keys in a fixed order, one fact per line, unknowns printed as `null`, estimates carry a basis, `rev` and `rev.date` on the state card, permanent number `vf-NNNN` in notebook order.
- Four audio loop sketches (syllable grid, line melody, page as score, card with gaps) and two stacks (56.8 s at 100 BPM; 142 s at 40 BPM with syllable-driven ducking), made with synthesised tones.
- An 11-track MIDI file for `vf-0001` at 40 BPM (pitch, duration, velocity and controllers per track), and five reel storyboard stills (A to E). Two reel videos were rendered before options were asked for and were withdrawn as sketches.
- Build scripts (comments of the issue): `build.py` to `build6.py`, `audio.py` to `audio3.py`, `midi.py`, `reel2.py`, `story.py`. Not verified in the session: no audio was listened to and no video watched.
- Research notes: scan provenance (63 spread files of 3300 x 2550 px at 300 dpi; file-saved times only, no capture dates), page measurements for `diary1` (6 stanzas, 22 lines, 90 words, 357 characters, 103 syllables), Instagram format limits as of 2026 (4:5 feed slides, five hashtags per post, music only on photo-only carousels from the platform's library), and the Met, Walt Whitman Archive and TEI manuscript-description models for a card.
- Repository state read on 2026-11-29: the repository is public; `site/data/j.json` holds transcriptions of all 123 pages; only `diary1` has author-verified lines (22 of 22); 32 pages are flagged for a public-or-withheld call.

## Author decisions (stated by him)

**Archive model**
- The work is an archive of a life's writing across substrates and periods (scans, earlier books, iOS Notes, iCloud, Photos, and a new notebook photographed in different places): "there's no main thing anymore." (2026-11-29)
- The archive is public-facing; the work is posted as artifacts first, and the structure can keep evolving.
- Reserve: "my instinct is drop it." A magazine or journal that wants the work could commission something new instead. (replaces the Reserve idea in the earlier release plans)
- Later, with an audience: live writing, Twitch, mediums aligned with the content.
- Wants a generative universe of discourse around the work that is alive, out of his control and "could not be called AI", like the AI Village. Whether it is published is left open (see below).

**Release and posting**
- "I think we need a lighter gate for the facsimile."
- Wants a template for posting each artifact, with the metadata as the post text ("I don't know if that's wise or not. We need to decide that").
- Once an artifact set starts on Instagram, it should be only that set until done.
- Start posting immediately; "just getting it out's important" (2026-11-29, reminder to himself that tweaks are not that important).
- Asked whether using one of the tags to reiterate the profile is wise. Not decided.

**Card and metadata**
- Location, device and folder names: "this is fascinating to me and should be used."
- Transcription "should be used--it's all part of the process--and my corrections as well"; then asked whether transcriptions should live in the application the profile funnels users to.
- Alt text "should be uniform and machine generated derived from metadata."
- The card as an image slide: "1 perhaps?"
- A viewer has no idea what "C" means and RELATED is unclear to a viewer.
- Invite users to witness: "perhaps 3 witnesses suggests one thing--5 another."
- An exact scan date "we most certainly should" have.
- Wants meter, verse, prosody, discipline and genre; wants Location, Weather and Planetary Charting.
- URLs can change and that must be solved.
- On the READINGS line: "this ties into my earlier witness feedback from above; but no."
- "you reduced where i didnt ask for reduction."
- The card "NEEDS uniformity--i essentially want it to be JSON (not literally)."
- The heat map "is visually not useful or valuable"; the card should be textual data that will be used for generating audio and visual data.
- Cards should be addable to later; when a second point of reference arrives, estimate "like archaeologists."
- Card: black with white font, "real simple, real clean", like the plain text file view; equal margins; about 10 fields per card, grouped into domains; original tight spacing, roughly square, centred with space above and below; syllables is one line and must not carry extra line numbers.
- Each card a different colour; then (replaces): one shared colour around the card set plus a smaller sliver per card, so one line can be removed.

**Look**
- The black background was "jarring as hell"; the background should be the image itself blurred, the artifact on top with a slight drop shadow. Then (replaces): each background should be the background of that specific foreground; wants the inverted-colour version with a shadow colour that pops.
- 2 to 3 shards fit on one slide; then (replaces): shards are the artifact broken into 2.
- Of ten versions: "i think 9 wins and i also like 6."
- Page set: red for the full page; the two halves get a smaller sliver around the red, marking them as subsets.
- Card set: the scheme from 6 but a solid grey background ("I don't know. We need to work on that").
- High quality, no pixelation.

**Reel**
- Wants 9 animated "so it can be presented as a reel carousel."
- After learning that reels are not swipeable: the reel "needs to be something else"; "3/4 poem and 1/4 metadata"; posts squared and centred; reels vertical, using the tops and bottoms. Replaced by his correction: "that ratio I provided earlier was purely for duration, not for layout."
- "Before you design videos from scratch, I want to be presented with a bunch of options. For everything, I want to be provided with a bunch of options." "You really jumped ahead."
- "i need to see them all" (the five reel movement options).

**Audio**
- A timeline long enough that all loops are stacked and every loop completes more than once; some loop more, some just twice.
- Syllable pulse as a timing agent or percussive; then (replaces): not a kick but an auto-pan or LFO ducking the other sounds.
- Tempo is his decision; "I feel like it could be slowed down a lot."
- Wants other methods of deriving audio data (researched in earlier chats).
- Wants MIDI with pitch, duration, velocity "and all other parameters defined as well."
- For the one word missing from the pronunciation dictionary, he chose the first of the pronunciations offered.

## Left open by the author
1. Which reel movement options (A to E) go further; where the metadata quarter sits (end, between stanzas, start); reel length.
2. BPM.
3. Which MIDI tracks make the stack.
4. Cover slide: a shard or the full page.
5. Card: confirm the removed line was the repeated `id` (not `domain`); final field list; the grey value; cyan as the card-set colour.
6. The five tags; whether `#versforms` stays.
7. The 32 flagged pages: post, withhold, or remove from the public repository.
8. Posting pace (one a day runs to late March; two a day ends late January).
9. Where the notebook was written and scanned, and at what precision.
10. Sharpness approach: never above true size, trace ink to outlines, or enlarge only for deliberately blurred backdrops.
11. The word for people who read ("witness" already means a source document in the archive) and the 3 / 5 thresholds.
12. Whether location and device appear at city/device level for photos and notes.
13. Whether the critic-derived discourse is published, under what label, and where.

## Plan / next steps
- Suggestion (assistant): four stages (Archive, Facsimile, Edition, Reception); verification gates the Edition, not the Facsimile.
- Suggestion (assistant): the lighter facsimile gate has four checks (no other piece exposed on the page, no named people visible, metadata stripped, caption as a catalogue card with an honest date range).
- Suggestion (assistant): Instagram announces; the citable record lives on the site with stable ids, plus a free dated deposit. Passages copied from other writers are cited by source, not transcribed.
- Suggestion (assistant): reader attestation on the site, a reading attested at three matching readers and settled at five. Machine output in the discourse lane labelled as machine output, not put under real critics' names.
- Suggestion (assistant): drop `#versforms` until readers are invited to post under it; proposed tags `#versforms #manuscript #handwriting #poetry #archive`.
- Author-directed, first batch: notebook scans in notebook order from `diary1`. Built on 2026-11-30 as `tools/facsimile_post.py` and `tools/facsimile_gate.py` (see `docs/facsimile.md`).
- Author-directed, options before design: render every reel, loop, stack and MIDI option for a page with none chosen. Built on 2026-11-30 as `tools/media_options.py` (see `docs/media-options.md`).

## Status
Open decisions above remain the author's. The 2026-11-30 and 2026-12-01 records implement the facsimile decisions; nothing has been posted to Instagram.
