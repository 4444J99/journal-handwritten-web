# Author decisions, consolidated

What the author has stated, across every chat record in `docs/chats/`, as one dated list. Read this
before asking him a question: if the answer is here, do not ask again. If a decision is listed under
"Left open", do not decide it for him; offer options and wait.

How to read it
- One line is one decision. The date is the date of the statement (America/New_York). `#N` is the GitHub
  issue that preserves it; where no issue exists the source is a record in `docs/chats/` (named
  `rec:` plus its slug).
- Only the author's own statements are listed. An assistant's suggestion is not here unless he accepted it,
  and then the line says so. Decisions the orchestrator made on his delegation (for example the Series order
  of p002 to p010) are not his statements and are not listed.
- Where a later statement replaces an earlier one, only the latest is listed, followed by "(replaces ...)".
  Tentative wording ("my instinct is", "maybe", "leaning") is kept as he gave it.
- The raw sources are the chat records, their exchange documents and the issues. This file is a digest of
  them and does not replace them. When a new chat adds or changes a decision, update this file in the same
  change as the chat record.
- Standing rules, always in force: no AI-written creative or interpretive text anywhere a reader sees it;
  presentation interfaces show the work alone, with menus and text hidden until tapped; this work is not the
  music project; nothing irreversible, no choice of which poems go public, no spending and no account creation
  without his word; an earlier approval in a chat is not permission for a new action (#10, #4, #90, rec:2026-11-05-versforms-launch-lanes).

## Release and posting

- 2026-10-31 · Ideal cadence for the finished poems is one poem per week, started as soon as possible, with the process part of the product (restates "probably just one" a week, 2026-10-27) (#40, #41, #31).
- 2026-10-31 · No money to spend; the launch must run inside his existing ecosystem (Cloudflare was his example) (#41).
- 2026-10-31 · He does not want outside gatekeepers' approval to define success; he intends to build his own audience and system (#42).
- 2026-10-31 · He wants press and critical attention for the project and sees the collection as a living organism (#43).
- 2026-10-31 · Social media is the messy process; the web artifact or app is the refined work (#45).
- 2026-10-31 · This project is the first thing he launches and the focus going forward; in the long term the website should become an app (#40).
- 2026-11-03 · Instagram is the main platform; TikTok and YouTube are possible (#60).
- 2026-11-05 · Today is launch day; every chat in the Project gets a plan and a record in the repository (#74).
- 2026-11-05 · The live site carries posted poems only (#75).
- 2026-11-05 · Posting goes "in order of the pages of the journal" (rec:2026-11-05-local-session-finish-and-launch).
- 2026-11-05 · Run the "Do now" list; for every "Ask first" item show what would be done and wait for his yes. "Yes, merge #73" covered PR #73 only (#90).
- 2026-11-10 · All decisions are delegated, except that the first public release of his artwork is prepared, not performed (rec:2026-11-10-launch-ledger-reconciliation).
- 2026-11-28 · First to release on Instagram: per post, for now, the original scans together with any photos he has of the poems. Metadata for every image must reach a standard before posting; it can be corrected later (#199).
- 2026-11-28 · On Instagram at least ("my instinct right now"), post all the originals one at a time; a second round pairs each with its revision. The other platforms are not decided (#200).
- 2026-11-28 · The social release of each piece is tracked by the same system as the rest of its history (#200).
- 2026-11-29 · Start posting immediately; "just getting it out's important" (#207).
- 2026-11-29 · Release means the facsimile on a lighter gate: "I think we need a lighter gate for the facsimile." Verification and copyright filing gate the later typeset Edition only (#207; `docs/plan.md`).
- 2026-11-29 · A template for posting each artifact, with the metadata as the post text; tentative ("I don't know if that's wise or not. We need to decide that") (#207).
- 2026-11-29 · Once an artifact set starts on Instagram, the posts are only that set until it is done. Which batch (scans, photos, notes) goes first was left to be worked out from what exists (#207).
- 2026-11-29 · Later, with an audience: live writing, Twitch, and mediums aligned with the content (#207).
- 2026-11-30 · Page 1 (`diary1`, `vf-0001`) posted to Instagram `versforms` as a single image with the catalogue card as the caption (recorded in `release/facsimile/posted.json`) (#253).
- 2026-12-01 · Posts only for now; reels, audio and MIDI wait (#253).
- 2026-12-01 · One image per page: the two half-page slides are not posted, "it doesn't increase the legibility." (replaces the two shards of 2026-11-29) (#253).
- 2026-12-01 · Archive by page for now; a page can hold several things, pieces are decided later and `piece` is provisional (#253).
- 2026-12-01 · Typeset is a separate post type with its own look, not extra slides on the facsimile post; reference: typeset as the Woolfs would have (#253).
- 2026-12-01 · Release in sets of three; cadence undecided ("one every three hours" floated) (#253).
- 2026-12-01 · Order across lanes (notes and photos interleaved by date, or one set at a time): "we'll decide that as we go." (#253).
- 2026-12-01 · Hand-off test: prepare the whole first set in one format so it can be checked as a batch and handed to Meta's Muse agent to post on a schedule (#253).
- 2026-12-01 · The corpus is not one notebook: photos, iOS notes and other elements belong to it; profile-level text must not describe a single notebook. Profile name, bio and links he writes himself (#253).
- 2026-12-01 · The visibility-flagged pages and the pages holding copied passages can all go into the posting batch; it applies to every such page (`release/facsimile/rulings.json`; recorded 2026-12-14).
- 2026-12-14 · "None of the pages should have been held back." The posts go in exact notebook order (lifts, for the facsimile post, the 2026-10-26 review of flagged pages and #409's hold on copied passages).
- 2026-12-15 · A live post's own date is enough to record it as posted (`release/facsimile/posted.json`; rec:2026-12-15-record-posted-live-833).

## Card and metadata

- 2026-11-28 · Take metadata from the photos that captured each piece "where we can"; combine the scan timeline with photo capture times to amalgamate dates (#198, #199).
- 2026-11-28 · All journal scans were made on one day after the journal was finished, so they only amalgamate dates; the photos and the Notes pieces "greatly predate the scans". Phone photos indicate when a poem may have been drafted; best guesses are acceptable (#199).
- 2026-11-28 · Each photo's and each poem's metadata should generate music, visual and other content, and each version generates different content (#199).
- 2026-11-29 · Location, device and folder names "should be used" (#207).
- 2026-11-29 · Transcription "should be used--it's all part of the process--and my corrections as well". Whether transcriptions live in the application the profile funnels users to is a question he raised, not settled (#207).
- 2026-11-29 · Alt text "should be uniform and machine generated derived from metadata" (#207).
- 2026-11-29 · The card also appears as an image slide ("1 perhaps?") (#207).
- 2026-11-29 · The card must not use unexplained codes: a viewer does not know what "C" or RELATED means (#207).
- 2026-11-29 · Readers should be invited to witness; "perhaps 3 witnesses suggests one thing--5 another" (#207).
- 2026-11-29 · An exact scan date is wanted: "we most certainly should" have one (#207).
- 2026-11-29 · He wants meter, verse, prosody, discipline and genre on the card, and Location, Weather and Planetary Charting (#207).
- 2026-11-29 · URLs can change and that must be solved (#207).
- 2026-11-29 · The READINGS line (confirmed / corrected counts) is not wanted on the card: "this ties into my earlier witness feedback from above; but no." (#207)
- 2026-11-29 · Do not reduce what he did not ask to reduce (#207).
- 2026-11-29 · The card needs uniformity, "essentially ... JSON (not literally)": fixed keys, one fact per line (#207).
- 2026-11-29 · The ink heat map is "visually not useful or valuable"; the card is textual data that will drive the generation of audio and visual data (#207).
- 2026-11-29 · Cards can be added to later; when a second point of reference arrives, missing fields are estimated "like archaeologists" (#207).
- 2026-11-29 · Card look: black with white text, "real simple, real clean", like the plain text file view; equal margins; about 10 fields per card, grouped into domains; roughly square, centred with space above and below; syllables on one line with no extra line numbers (#207).
- 2026-11-29 · Card colour: one shared colour around the card set plus a smaller sliver per card, so that one line can be removed (replaces "each card a different colour", same day) (#207).
- 2026-12-01 · Metadata lives in the caption only; no card slides (replaces the card as image slides of 2026-11-29) (#253).
- 2026-12-01 · Tags come from the record's metadata, not chosen per post; five are required (#253).
- 2026-12-01 · Form and prosody (free verse, blank verse, iambic, stress) and mode (aphorism, romantic, expressionist, modernist) go on the record. Judgement fields are filled three ways: he assigns them, readers assign them, or they stay `null`; he noted that the measured fields also rest on judgement (#253).
- 2026-12-01 · Later evidence changes metadata: a phone photo of page 1 suggests an earlier writing date than "2014/2015"; its date is in his Photos library, not yet given (#253).
- 2026-12-01 · `related` shows only links he has confirmed (today `diary1` and `diary62a`) (#253).

## Look

- 2026-11-04 · Avatar: remove the words; extend the arms to match the legs' angle in a different direction (#70).
- 2026-11-29 · The black background was "jarring as hell"; the background should be the image itself, blurred, with the artifact on top and a slight drop shadow (#207).
- 2026-11-29 · Each background is the background of that specific foreground piece, in the inverted colour, with a shadow colour that pops (replaces the single blurred backdrop, same day) (#207).
- 2026-11-29 · The artifact is cut into 2 shards, not 3; 2 to 3 shards can fit on one slide (#207).
- 2026-11-29 · Of ten treatments, "i think 9 wins and i also like 6" (#207).
- 2026-11-29 · Page set: red for the full page; the two halves get a smaller sliver around the red marking them as subsets (#207).
- 2026-11-29 · Card set: the colour scheme of treatment 6 on a solid grey background, grey still to be worked out ("I don't know. We need to work on that") (#207).
- 2026-11-29 · High quality, no pixelation (#207).
- 2026-11-29 · "these little tweaks are not that important, and just getting it out's important" (#207).
- 2026-12-01 · Launch with style 6, not treatment 9: asked which variant looked most like a museum display, he approved page 1 as flat mid grey `rgb(128,128,128)` with a soft natural shadow, no coloured shadow or sliver, on a 1080 x 1350 canvas (replaces treatment 9 and the page-set red of 2026-11-29 for posts) (#253).

## Reel

- 2026-11-03 · Interested in a 9:16 story format: photo over page over wallpaper, each layer moving (#68).
- 2026-11-29 · He wants treatment 9 animated "so it can be presented as a reel carousel" (#207).
- 2026-11-29 · After learning reels are not swipeable: the reel "needs to be something else"; posts are squared and centred; reels are vertical and use the tops and bottoms (#207).
- 2026-11-29 · "3/4 poem and 1/4 metadata" applies to duration only, not layout (replaces the layout reading, same day) (#207).
- 2026-11-29 · Before any video is designed he wants to be shown "a bunch of options. For everything" (#207).
- 2026-11-29 · He asked to see all five reel movement options (A to E): "i need to see them all" (#207).

## Audio

- 2026-10-27 · Build a synthetic voice from his own recordings only, to read the poems dynamically; both forward and backward banks; the method reusable in other projects (#22, #23).
- 2026-10-29 · Ambience comes only from his own recorded voice (consonants, vowels, vocal sounds); it is generative and responds to the text and the reader's selection (#34).
- 2026-11-28 · The information derived from the variorum pieces' metadata should be used "to create generative scores of audio for the work"; he then asked for deep research on past and present systems and the tools that fit, and accepted the research plan as proposed ("Start research") (#204).
- 2026-11-28 · He expects generated music to sound completely different for each script a poem is translated into (#201).
- 2026-11-29 · A timeline long enough that all loops are stacked and every loop completes more than once; some loop more, some just twice (#207).
- 2026-11-29 · The syllable pulse is a timing agent or percussive; then not a kick but an auto-pan or LFO ducking the other sounds (replaces "percussive", same day) (#207).
- 2026-11-29 · Tempo is his decision; "I feel like it could be slowed down a lot" (#207).
- 2026-11-29 · Wants other methods of deriving audio data, as researched in earlier chats, and MIDI carrying pitch, duration, velocity "and all other parameters defined as well" (#207).
- 2026-11-29 · For the one word in vf-0001 missing from the pronunciation dictionary, he chose the first of the pronunciations offered; this is not a general rule for other words (#207).

## Archive model

- 2026-10-24 · This work is not the music project; it gets its own identity and its own existence, focused on writing and handwriting, and he mentions it from his personal profile (#4).
- 2026-10-24 · The journal source is the diary on the music project's site (#5).
- 2026-10-24 · Three paths: a handwriting font; preservation of all content including the words; dynamic presentation of the handwritten work (#6).
- 2026-10-24 · The goal is 100 full, finished poems: journal poems are edited and new ones written, and every edit is kept as a version behind the newest (restated 2026-11-28 as filling the original set out to 100 and numbering all of them) (#63, #200).
- 2026-10-24 · Others should participate in some form (#64). Whether participation counts toward the 100 and whether numbering is fixed in advance were delegated to logic on 2026-11-05 (rec:2026-11-05-local-session-finish-and-launch).
- 2026-10-24 · A numbered n/100 release was floated as a limited series (#62); superseded for the corpus as a whole by the entry dated 2026-11-25 below.
- 2026-10-26 · Copied passages are cited by source and opening words only; flagged pages need his review before release (rec:2026-10-26 journal build chat, #14).
- 2026-10-28 · He wants to learn writing systems and use the poem series as the vehicle, and to translate other work later (#33).
- 2026-11-05 · Splitting into a public repository and the private archive repository (#76, #84). Replaced on 2026-11-25 by public-by-design below.
- 2026-11-25 · `journal-handwritten-web` is intentionally public; safety is custody separation: device capture stays in the private capture repository, raw exports stay outside git, and only public-safe metadata enters this repository (replaces the private-repository rule of 2026-11-05) (rec:2026-11-25-public-multilane-readme, rec:2026-11-25-witness-chronology-integration).
- 2026-11-25 · The corpus is multi-lane and unbounded: `C` the notebook, `N` standalone original-era Notes, `P` unmatched photo witnesses, more possible. Piece identities are not capped at 100; a 100-poem selection and the Instagram Round 1 schedule are projections of the Grand Chronology (partly replaces the 100-slot ceiling of 2026-10-24) (rec:2026-11-25-public-multilane-readme).
- 2026-11-25 · Two-Clock Rule: scan time (`digitized_at`) is never a composition-date bound. Capture is read-only, nothing is auto-confirmed, and the live harvest and link confirmation wait for his own choice of album, folder and year and his review (rec:2026-11-25-witness-chronology-integration).
- 2026-11-28 · Genesis sigla are standardized across all components to `C` (Codex) and `S` (Supplementum), retiring the earlier `A` and `I` (#198, #200).
- 2026-11-28 · Every level of the work is addressable: collection, piece, paragraph, sentence, line, each part of each word, each character; revisions continue indefinitely ("maybe I'll return to it again in 10 years"); in-text citations, notes and footnotes are part of the project (#200).
- 2026-11-28 · The Notes-app pieces made around the time of the originals belong to the project and are collected and worked into the hand-written poems (#199).
- 2026-11-28 · An "archival civilization" is built around the work, with three avenues: the work, the archiving process, and the literature and critique around it (#199).
- 2026-11-28 · All the notebook's chat sessions are externalized on GitHub so other agents can use the brainstorming and research (#199).
- 2026-11-29 · The work is an archive of a life's writing across substrates and periods, and "there's no main thing anymore" (#207).
- 2026-11-29 · The Reserve (a set of poems held back from every online appearance) is dropped: "my instinct is drop it". A journal that wants the work could commission something new (replaces the Reserve of the 2026-10-27 release plan; no decision by him to keep it is recorded, the 2026-10-31 summary line was corrected on 2026-11-05) (#207).
- 2026-11-29 · He wants a generative universe of discourse around the work, alive, out of his control and "could not be called AI", like the AI Village (#207).
- 2026-11-28 · The critical work is not just AI-generated reviews: critics' methods are taken apart "through sort of mathematical statistics and algorithms" and the algorithmic version is given the author's work (#199).
- 2026-11-28 · The eleven poets he listed are his touchstones and peers, "like my thesis committee", separate from critics; individual research per poet on prosody and body of work; he accepted the assistant's operationalizing suggestions ("yes ... to everything you're suggesting") and asked for one universal prompt and then one per author (#203).
- 2026-11-28 · On the three literary lineages put to him he did not choose: "To me, it means all three" (#202).
- 2026-11-28 · He wants to translate his own poems into other scripts himself, learning them as he goes, and to use this to collaborate with speakers and writers and build a network (#201).

## Copyright

- 2026-11-29 · Copyright filing gates the later typeset Edition, not the facsimile (`docs/plan.md`, recording #207).
- Group registration of unpublished works (GRUW): no decision stated by him; skipping it was an assistant suggestion. Listed under "Left open" (#41, #106).

## Site

- 2026-10-24 · The private prototype may carry personal details as long as no one's last name appears; its URL stays private to him (#9). The site stays private until review, naming and the Reserve are settled: asked whether to go live he chose "Not yet" on 2026-10-27 (#29). Replaced on 2026-11-05 by the live public site below.
- 2026-10-24 · No AI-written creative or interpretive text is visible in any audiovisual or creative project; technical writing may be AI-generated through a style guide. Presentation shows only his text; menus and other text are hidden until revealed on tap (#10).
- 2026-10-24 · He wants an infinite canvas with the writing in all directions (#11).
- 2026-10-25 · He likes the canvas direction: harden it, make it smoother, fix mobile controls; combine the earlier versions as the other side of the coin; arrangements that are not in linear order are new every time (#12).
- 2026-10-25 · All three versions go into the merged piece (#13).
- 2026-10-25 · He accepted all six of the assistant's next-step suggestions (#15).
- 2026-10-26 · He wants read-progress tracking ("collectible") in every mode and next and previous navigation from a focused item as well as return (#16).
- 2026-10-26 · He wants footnotes, endnotes in the manner of Infinite Jest, and a critical and context layer; placement is not decided. One note type is a personal reflection on who and where he was when writing, retrospective for old poems and current for new ones (#17, #18).
- 2026-10-27 · He accepted all seven suggested fixes to the merged piece, v4 (#21).
- 2026-10-28 · Nested units from character up to the whole piece, each open to modulation and remix; every visit different, driven by location, time of day, weather and movement; tap or click triggers animation around a letter, word or poem (#32).
- 2026-10-28 · A later phase breaks the language down to roots and glyphs using his linguistics repositories (#12).
- 2026-11-03 · He wants a game layer: things locked, ciphered or hidden, crosswords and other puzzle forms; all clues and hidden messages are written by him (#52).
- 2026-11-05 · The site is hosted on his Cloudflare account and is live; the public name is `versforms`, the public page title is exactly `versforms`, the public font family is `ajp-scribbles` ("it is my handwriting ... something like my name"); Cloudflare is connected by the dashboard Git link (#75, rec:2026-11-05-local-session-finish-and-launch).
- 2026-11-05 · The journal scans exposed in the music project's public repositories: report only, no action (rec:2026-11-05-versforms-launch-lanes).
- 2026-11-05 · Design of the merged piece: the structure can be seen as glyphs, letters, word parts, words, lines, stanzas or poems, as a "cityscape building"; the building's shape is the centred line-length profile; the unit is chosen by both zoom and a hidden selector; the macro view and the spiral are different ways of viewing the same thing; when zoomed into a poem, the animation fills the dead space beside and behind it with the poem's own words, dense and unreadable; every decision must serve an aesthetic purpose (rec:2026-11-05-local-session-finish-and-launch).
- 2026-11-06 · Reader menu: mainly hidden, entered through a small icon or drawing; he accepted the assistant's recommendation of a bold hamburger launcher with a small handwritten `menu` label and the crown inside Menu and About, and approved a small backing that reverses the canvas and text colour roles. He will write the About text himself (rec:2026-11-06-reader-navigation-and-about).
- 2026-11-06 · Strip unpublished page ids from public output, blank optional font provenance fields while keeping required licence notices, remove the public global verification-status line; the diary1 repair is not deferred until after publication (rec:2026-11-06-studio-publish, rec:2026-11-06-publication-metadata-diary1).
- 2026-11-07 · He wants everything in the project (versions, drafts, design variations, research reports) as an interactive web app, "the playground", a companion to the live sites; all the sites follow the same design principles; claude.ai artifacts are part of it natively, with no links that bounce to claude.ai (rec:2026-11-07-playground).

## Studio

- 2026-11-05 · The review studio stores its data in prefixed tables of an existing database while the Cloudflare database cap is reached (rec:2026-11-05-local-session-finish-and-launch, rec:2026-11-05-versforms-launch-lanes).
- 2026-11-05 · He created the Cloudflare Access application himself and asked that the studio sit behind it; he runs the login commands himself (rec:2026-11-05-local-session-finish-and-launch).
- 2026-11-05 · Studio exports go to GitHub (#86).
- 2026-11-05 · The font tooling is installed in its own virtual environment so the embedded font's internal name can be renamed (rec:2026-11-05-local-session-finish-and-launch).
- 2026-11-05 · He wants the claude.ai Project's downloaded files placed on the archive volume where they belong (rec:2026-11-05-local-session-finish-and-launch).
- 2026-11-06 · Implement the supplied Studio publishing plan and proceed with the reviewed merge and deployment steps; no paid subscription is activated to get around the CPU limit (rec:2026-11-06-studio-publish).

## Left open

The author has stated these as undecided, or has asked to be shown options first. Do not decide them for him.

1. Reel: which of movements A to E go further, where the metadata quarter sits (end, between stanzas, start) and the reel length (#207).
2. Audio: BPM, and which MIDI tracks make the stack (#207).
3. Cover slide: settled 2026-12-01, one image per page (#253).
4. Card: whether the line removed was the repeated `id` (not `domain`), the final field list, the grey value, cyan as the card-set colour (#207).
5. Tags: settled 2026-12-01, five derived from the record (#253). Still open: the form of each page, which sets the fifth tag and the caption's opening line.
6. The 32 flagged pages: posting them was settled 2026-12-01. Still open: whether any is removed from the public repository (#207).
7. Posting pace: sets of three (2026-12-01); cadence and start undecided, the proposed 09:00 / 12:00 / 15:00 schedule not confirmed (#253).
8. Where the notebook was written and scanned, and at what precision; whether location and device appear at city or device level for photos and notes (#207).
9. Sharpness: never above true size, trace ink to outlines, or enlarge only for deliberately blurred backdrops (#207).
10. The word for people who read ("witness" already means a source document) and the 3 and 5 thresholds (#207).
11. Whether the critic-derived discourse is published, under what label, and where (#207).
12. Whether the original-era Notes take a third siglum `N` or sit inside `C` and `S` with a source-medium tag, and whether they count in the 100 slots (#199).
13. Which Photos album or date range and which Notes folder to harvest (#199, rec:2026-11-25-witness-chronology-integration).
14. Which platforms besides Instagram; how many original poems there are ("It might be 60 something. It might be 50 something."); how to release and number generally; whether original and filled-in sets are numbered as separate ranges or interleaved (#200).
15. First language and script to pilot for translation, and which kind of collaborator to invite first (#201).
16. Which of the three literary lineages is closest to the reading experience, and which precedent cluster is most useful (#202).
17. Which committee poet opens as Dossier 1 (#203).
18. Group registration of unpublished works (GRUW): undecided; the Studio path honours a recorded policy of exactly `skip` (#41, #106).
19. Placement of footnotes and endnotes (#17).
20. Business model: all product types and models are open, nothing ruled out (#27).
21. First posting date and the first poem for the Edition (`docs/plan.md`, rec:2026-11-05-t03-release-preparation).
22. Name, handles and domain beyond the account `vers.forms` and the title `versforms` (#41, #51).
23. Posting the pages that hold copied passages was settled 2026-12-01. Still open: whether a photo witness becomes a second slide where one exists (#253).
24. The date of the phone photo of page 1, and whether the posted page 1 caption is edited to the revised caption (#253).
