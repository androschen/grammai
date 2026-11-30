# Changelog

## 0.32.3

- Rotate Today through the Mandarin conversation goals before repeating one.

## 0.32.2

- Prioritize newly saved Mandarin cards in Today and rotate through the deck before repeating cards.
- Keep explicitly selected speech languages authoritative when routing translations.

## 0.32.1

- Rename the saved-card creation button and dialog to Add Card.

## 0.32.0

- Add cards from pasted Hanzi with pinyin, an editable Indonesian meaning, and a local AI word breakdown.
- Keep the conversation finish controls visible while scrolling.

## 0.31.1

- Make the final conversation step resumable from Today and show when the attempt is saved.
- Keep the reply in place after a failed save and provide a retry action.
- Judge the current reply against the current situation and show an explicit local AI verdict.

## 0.31.0

- Combine saved Mandarin cards and a conversation attempt in Practice Today.
- Resume daily progress and see streak milestones and the next conversation review.

## 0.30.1

- Show tone-marked pinyin alongside Hanzi in Today’s practice and the Chinese communication path.

## 0.30.0

- Start an authored Mandarin exercise from Practice Today with English controls and Indonesian guidance.
- Recall due expressions in a different situation before revealing the answer. Finish by typing and report the help you used to see your next review date.
- Keep saved-card speaking, the standalone Chinese path, and card reviews available from Today.

## 0.29.4

- Keep the studied expression visible during guided speaking, with the reply situation labeled separately.
- Preserve the exercise through recording; recall practice still hides answer hints.

## 0.29.3

- Show daily progress, streaks, and reminder status only on Practice Today.
- Start or resume a review directly from the topic deck list.

## 0.29.2

- Keep speaking lessons playable when generated word notes are missing, too long, or invalid.
- Use the saved sentence and translation for speaking practice if lesson generation fails.

## 0.29.1

- Keep long speaking feedback and practice controls accessible by scrolling.
- Clear feedback when the checked reply is edited and prompt for a complete request when a Chinese path reply is only one character.

## 0.29.0

- Add a small Chinese conversation path with Indonesian guidance: ask for repetition, slower speech, and word meanings.
- Practise two different situations, with optional local AI feedback and learner-reported support use.
- Revisit goals after one or three days, keeping speaking records separate from saved-card grades. Lessons work without AI generation; Windows Chinese voices enable listening.

## 0.28.0

- Teach saved expressions before speaking, with word chunks, meanings, usage and Chinese/Thai readings.
- Add guided sentence starters, editable transcript confirmation, native-language feedback and later recall with teaching always available.

## 0.27.1

- Use compact speaking controls with microphone, stop, hint, example, next and done icons and accessible tooltips.

## 0.27.0

- Add local speaking situations with varied daily tasks, optional hints and editable spoken replies.
- Add microphone level feedback, early Stop recording, short transitions and another-situation practice.

Versions 0.7.2–0.9.7 below describe local desktop builds first published together in v0.9.8.

## 0.26.1

- Refine Practice typography, spacing and reading surfaces across Today, Speak and card review.
- Put reply controls before the sample-answer action and enable feedback once a reply has been entered.

## 0.26.0

- Put a saved expression, its meaning and speaking actions at the center of Practice → Today, with progress and review topics alongside.
- Open the existing sentence detail panel by clicking transcript text. Hold the reading position and use Jump to live to resume following the transcript.

## 0.25.0

- Give Practice its own sidebar destination, with Today, Speak and Review cards.
- Practice one reply or a short set drawn from reviewed saved expressions.
- Record a reply locally, edit the transcript, and request feedback from the local learning model. Typed replies and pronunciation playback are also available.

## 0.23.0 (local build)

- Show daily unique-card progress, new/review totals, weekly goal markers and a goal-based streak inside Practice, with a compact strip during sessions.
- Add a configurable daily goal and optional reminder suppression after completing it; stop suppressing a reminder after just one review.
- Show reminder eligibility and Windows delivery status, and distinguish failed attempts from successful delivery.
- Persist daily records independently of cards, deduplicate repeated ratings, and recover interrupted writes from saved review receipts. Start tracking without inventing old history.

## 0.22.0 (local build)

- Add topic decks inside Practice with a configurable daily mix of new cards and due reviews; preserve Reveal, Again, Remembered and Skip.
- Prepare five local AI sentence drafts on demand, with meanings and word breakdowns, and review/edit selected drafts before saving. Skip duplicates and label generated examples clearly.
- Categorize existing cards without changing notes, recordings or due dates. Keep legacy cards in My conversations.
- Share the daily new-card allowance across topics and languages, persist introductions across restarts, and expose practice limits under Settings → Learning.

## 0.21.0 (local build)

- Add opt-in daily practice reminders under Settings → Learning, with a local reminder time and native Windows test notification.
- Send at most once daily when cards are due, skip days already practiced, and expire missed reminder times after 15 minutes. Keep reminder state across restarts.
- Open a five-card due session from the notification without changing live transcription or resetting practice already in progress.
- Add optional Start with Windows in the tray, notification identity/protocol registration and uninstall cleanup. Keep startup and reminders off by default.

## 0.20.1 (local build)

- Populate Dictionary automatically from saved word breakdowns, with contextual meanings, pronunciation, reasons, original sentences and linked recordings. Browsing makes no model requests or new cards.
- Combine repeated words and meanings across sentence cards; retain separate senses and prefer explicitly saved word notes/schedules.
- Add individual suggested words to practice on demand, keeping sentence cards and their review schedules unchanged.

## 0.20.0 (local build)

- Add a personal Dictionary inside Learning deck, grouping saved expressions by language and meaning with pronunciation, notes, saved dates and real conversation examples.
- Add examples to an existing meaning without changing its definition or practice schedule; keep different meanings separate and retain all legacy cards without migration.
- Select words in saved sentences and word breakdowns to prepare cards using the existing local learning assistant. Browse without starting inference.
- Reuse original saved recordings and include every linked example in storage accounting, cleanup protection and deck ZIP backups.
- Practice dictionary meanings with additional examples after Reveal, and keep unsaved dictionary notes when navigating.

## 0.19.1 (local build)

- Prevent mouse-wheel changes on closed dropdowns across Settings, model profiles, audio/language controls, deck filters, replay speed and setup. Open dropdown lists remain scrollable and keyboard selection still works.

## 0.19.0 (local build)

- Assign installed speech models separately to Chinese, Thai, English, Indonesian and Auto / mixed, with optional language profiles and no automatic downloads.
- Keep one speech model active, finish the current utterance before switching, and show actual model/backend telemetry and a reason when a missing profile uses the shared fallback.
- Preserve existing selections by default, validate saved assignments, protect referenced models from removal, and keep inactive-language edits from restarting live inference.
- Apply the source-language assignment to audio rechecks and selected-model compatibility tests while retaining shared translation and learning settings.

## 0.18.0

- Prevent delayed setup-close callbacks from running after the dialog is deleted.

- Redesign Storage into saved recordings, learning deck and models, with an audio quota gauge and full-limit guidance. Keep RAM, test results and card deletion under Advanced.
- Preview unused recording cleanup, then recheck references and file identity metadata before removing only the reviewed files.
- Add atomic local ZIP backups containing card text, notes, explanations and shared linked recordings, with checksums and missing-audio reporting. Exclude models and application settings.
- Count managed model folders, configured files and known caches without double-counting shared/hardlinked files; report partial downloads separately and scan off the UI thread.
- Link directly to Manage models, keep quota edits under Save changes, and retain recordings when deleting cards from Storage for separate cleanup.

## 0.17.0

- Simplify the Windows installer to a branded welcome with location/shortcut controls and an Install & open action; choose models after launching the app.
- Replace technical setup pages with feature-based Transcription, Subtitle translation and Learning assistant choices, download sizes and expandable Advanced controls.
- Show per-feature downloads, retained progress, reconnect/retry actions and cancellation. Defer optional learning downloads while preserving partial files.
- Gate Start on completed compatibility tests and display the actual CPU/GPU result, fallback reason and explicit CPU/GPU retry actions.
- Keep learning AI independent of subtitle translation during setup, and preserve selections made while hardware detection finishes.

## 0.16.1

- Retry interrupted model/runtime transfers up to five attempts, resuming verified-size partial downloads with cancellable backoff.
- Retain bytes from interrupted reads and identify the failed file and download host with actionable retry guidance.
- Share recovery between model management and legacy learning setup while preserving SHA-256 checks, strict resume validation and normal TLS verification.

## 0.16.0

- Organize Models settings by Transcription, live Translation, and Learning assistant, with direct downloads and shared Qwen weights.
- Replace the flat component list with a separate Manage models page: categorized storage totals, per-model verification, deletion/disconnection and advanced runtime tools.
- Distinguish not downloaded, incomplete and detected files; validate sizes and required runtime files without hashing models on the UI thread.
- Protect selected/shared models and runtimes, preserve external originals when disconnecting, and rediscover nested runtime installations.
- Include the first-run setup, learning downloads and CPU/GPU fallback improvements prepared in 0.15.4.

## 0.15.4

- Show first-run setup when configuration is partial or required models/runtimes are missing, even if a copied setup flag says complete. Preserve working existing installations.
- Detect Windows display adapters before model runtimes exist; recommend GPU-capable setup provisionally and verify actual allocation in the compatibility test.
- Add direct Learning assistant downloads for Qwen and the selected CPU/Vulkan runtimes. Automatic mode includes a CPU runtime without duplicating shared weights.
- Show CPU-only selection, GPU fallback reasons, GPU retry, and the backend actually verified during a speech-model switch.
- Resolve legacy model paths dynamically after model-folder changes and add isolated clean-PC onboarding and installation regressions.

## 0.15.3

- Disable Settings Save changes until configuration is edited. Reverting changes, successful saves, and completed model switches clear the unsaved state; failed saves retain edits for retry.
- Track live noise/appearance previews, language and model choices, storage limits, and learning settings without polling or inference work.

## 0.15.2

- Fix invisible task helpers intercepting Settings tab clicks during ordinary navigation. Task footers now own their controls and occupy their intended layout positions.
- Verify navigation with real window-level pointer clicks, including task progress, both themes, and display scaling.

## 0.15.1

- Separate live translation model selection from optional AI refinement; choose history only or history and current subtitles.
- Reuse existing pinned Whisper base caches without another download; distinguish incomplete model files from installed models.
- Show actual per-sentence speech, translation, refinement, and fallback information behind an accessible info icon. Keep translation history visible and refinement markers compact.
- Preserve legacy refinement preferences and Qwen ASR backend selection across restarts.

## 0.15.0 — Switch local speech models

- Add Whisper large-v3 and experimental Qwen3-ASR-1.7B alongside Turbo and the CPU base model. Native dropdown rows show download/check icons, accessible installation labels and a separate running marker.
- Download only after an explicit click, with pinned sizes, checksums, resume and cancellation. Optional speech downloads leave the active recognizer running.
- Save speech changes through a serialized load-and-transcribe check. The old worker releases its model first; failed checks retain the previous selection and resume the prior recognizer.
- Run Qwen speech locally through a separate resident, authenticated loopback CrispASR CPU/Vulkan process. Existing Qwen3-4B text translation and learning remain separate.
- Fix the bundled benchmark fixture's missing Path import. Add regression coverage for dropdown stability, downloads, switching, rollback and GPU confirmation.

## 0.14.1 — Models interaction and layout fix

- Fix an empty sibling widget intercepting mouse input on Settings → Models. Construct overview and component pages with correct widget ownership instead of moving raw layout items.
- Match the approved Models design more closely with compact role cards, visible running/shared-model badges, fewer nested tabs and a visible component list.
- Add window-level pointer regression tests for selectors, component navigation, setup and test actions, plus packaged input hit-testing.

## 0.14.0 — Modular setup and models

- Add a first-launch setup assistant with explicit component selection, download sizes, storage location and real compatibility/speed checks. Existing preferences retain their model paths and skip onboarding.
- Separate pinned CPU speech, GPU speech, fast translation, shared Qwen weights and CPU/Vulkan runtimes. Downloads resume, verify checksums and activate atomically; model downloads never start implicitly during inference.
- Add inline component management, verification, repair rollback and verified managed-model relocation. External files are reused in place and never removed by the manager.
- Remove AMD-only AI selection and fixed thread assumptions; add explicit CPU inference, generic Vulkan device selection and optional installed CPU fallback. CUDA-specific packages remain a later addition.
- Keep selected and running status separate, preserve model selection when changing decoding effort, and block conflicting inference while component tasks run.

## 0.13.1 — Detect installed language voices

- Enumerate Windows speech voices across every supported installed locale instead of only the default language. Chinese, Thai and Indonesian voices no longer remain hidden behind the English locale.
- Select the matching locale before selecting its voice for playback, and reject mismatched or Cantonese-only voices for Mandarin pronunciation.
- Keep the same Listen controls and capture/replay safeguards. No registry edits, voice downloads or additional models are required.

## 0.13.0 — Local pronunciation

- Add compact Listen/Stop and normal/slower Windows pronunciation to reply suggestions, saved card details and Practice. Recall mode unlocks pronunciation only after Reveal.
- Choose an installed voice matching Chinese, Thai, English or Indonesian; show a missing-voice state and recheck control instead of using the wrong language. No automatic voice downloads, model inference or persisted speech files.
- Keep generated pronunciation separate from saved original conversation audio. Coordinate playback, cancellation, page changes and capture suppression so the app does not transcribe its own voice.

## 0.12.0 — Speaking reply suggestions

- Add an on-demand reply icon to Sentence details. Local Qwen suggests two short replies using only the original transcript and nearby original dialogue, with local Pinyin/Thai romanization and meanings in the configured explanation language.
- Reuse the existing serialized model service and bounded session cache. No model runs when opening details or saving. Active context translation must be paused explicitly before its model is used for replies; hiding/closing requests cancels them.
- Validate bounded reply drafts, reject clear language mismatches and show incomplete-context responses instead of guessing. Suggestions remain AI drafts, never sent or graded.
- Save checked generated replies in a separate popup with notes and the heard question as context. Mark their provenance in the deck and later explanations; never attach the question's recording to a generated response.
- Invalidate replies and pending save confirmation when the original transcript changes. Preserve existing cards, audio, preferences and review schedules.

## 0.11.1 — Saved time and smoother card saving

- Show the original save date/time on deck rows and card details, with full local date, seconds and UTC offset in the tooltip. Existing recorded timestamps are reused; missing or invalid timestamps are clearly unavailable.
- Keep creation timestamps unchanged when editing notes or saving the same card again.
- Close vocabulary and sentence Save to deck popups only after the card and selected audio commit successfully. Failures retain the popup, meaning and notes.
- Show a brief Card saved confirmation and refresh visible deck cards without discarding unsaved note drafts, filters or Practice progress.

## 0.11.0 — Saved original audio

- Save original sentence audio with vocabulary and sentence cards, with a default-on opt-in toggle and preview when the session clip is available.
- Replay saved recordings in card details and Practice with one Play/Stop button and 1× / 0.8× speed. Recall mode unlocks audio after Reveal.
- Keep compressed Opus recordings locally across restarts; cards sharing the same recording use one file. Encoding and decoding run in background jobs, and replay reuses capture feedback suppression.
- Add a 100 / 250 / 500 MB budget (250 MB default), storage usage and explicit unused-recording cleanup in Settings → Storage. Removing a card's audio preserves its text, notes and schedule; shared recordings remain until their final reference is removed.
- Support expired clips, missing files and text-only cards without losing card content. Existing cards cannot recover recordings that were never saved.

## 0.10.2 — 2026-10-24

- Apply one compact Save to deck form to selected expressions and full sentences: language badge, expression, pronunciation, editable meaning, conversation example, notes, confirmation and a full-width Save action.
- Keep word explanations and original context available in an expandable section; selecting translated text remains clearly distinguished from original speech.
- Prevent save fields from stretching with popup height, keep short meanings free of unnecessary scrollbars, and preserve original conversation snapshots and notes during revisions and retries.

## 0.10.1 — 2026-10-24

- Center noise-threshold markers on the visible audio track in both the header and Audio settings while retaining the larger drag target.
- Add an explicit gap between the learning card browser and detail pane, with consistent inner padding and aligned reading sections.

## 0.10.0 — 2026-10-24

- Unify all workspaces with one mint-accented light/dark theme, common typography, icons, reading sections, and theme-aware meters and revision highlights.
- Keep Settings and Resources inside the sidebar shell, alongside Conversation and Learning deck. Capture, subtitles and theme controls stay in the shared header.
- Preserve unsaved settings drafts when navigating; save merges intentional edits with newer external changes. Audio and subtitle previews revert when leaving Settings. Discard restores saved settings.
- Show selected conversation rows, retain their highlight after AI refinements, and use a single sentence detail panel with compact-window Back navigation.
- Simplify subtitle appearance controls, put layout details under Advanced, and present real app CPU, RAM, GPU and GPU memory history in a shared resource page.
- Keep learning card notes, due dates, Practice state, inference settings, and saved data compatible with previous versions.

## 0.9.9 — 2026-10-24

- Refresh the embedded learning deck with a focused expression header, soft lavender accents, separated word rows, visible notes, and compact language-colored card previews.
- Add a completed-card progress bar to Practice; retain existing Again/Remembered scheduling and Skip without rescheduling.
- Keep saved data, on-demand AI requests, keyboard copying, and compact single-window navigation intact. No model or storage format changes.

## 0.9.8 — 2026-10-24

- Open Learning deck as a persistent main-window page from the sidebar, with Cards and Practice in the same application shell.
- Show card details beside the list on wide layouts and use an inline Back action on compact layouts.
- Preserve searches, per-card note/edit drafts, and Practice progress across navigation. Read newly saved cards when returning without rebuilding the page.
- Keep play/pause, subtitles, theme, and current audio-device status available while learning. Navigation does not toggle transcription.
- Reuse card/deck content widgets; retain standalone diagnostic hosts and the existing Save to deck popup.

## 0.9.7 — Local desktop build

- Match learning cards and Save to deck to the approved reading layout, with sentence examples, aligned word rows, quiet section separators, and editable notes.
- Move expression/meaning corrections behind a pencil action. Saving notes preserves review schedules and saved explanations without reconfirming meaning.
- Stop merging every selection into one word row. Keep model-supplied word boundaries, and add an explicit local refresh for older breakdowns that bypasses the session cache.
- Keep preparation regeneration attached to the actual card draft so the saved explanation matches what is shown.

## 0.9.6 — Local desktop build

- Save original-speech sentence meaning, word/phrase explanations, and contextual reasoning with learning cards. Notes and existing cards remain compatible.
- Show saved explanations only after Practice Reveal; opening and revealing saved explanations require no model calls.
- Add on-demand explanation generation for existing cards and local follow-up questions. Serialize model work, allow cancellation, and retain text-only storage quotas.
- Use deterministic Chinese/Thai pronunciation and group selected expressions. Explain bounded source excerpts explicitly; local AI drafts still require checking.

## 0.9.5 — Local desktop build

- Reserve fixed subtitle width and row heights without shrinking fonts. Long text pages within the overlay; full text remains in history.
- Use one optional pronunciation row, preserve bottom anchoring, and stop paging while hidden. New speech replaces pending pages.


## 0.9.4 — Local desktop build

- Clarify due-card practice with expression focus, recall instructions, and hidden pronunciation until reveal.
- Add Skip without changing review schedules and a compact session summary. Practice stays local with no AI inference.


## 0.9.3 — Local desktop build

- Consolidate speech and translation choices on Models, with selected model summaries and separate live runtime status.
- Hide thread counts and speech/Qwen paths under Advanced; keep explanation preferences under Understanding.
- Correct GPU preset descriptions and automatic refinement guidance.


## 0.9.2 — Local desktop build

- Detect missing capture chunks by sequence number and reset partial speech/overlap before decoding subsequent audio.
- Clear live translator context after replay pauses or audio discontinuities without reloading models.
- Add a read-only accuracy configuration audit with physical Windows profile-path verification.

- Recover a missing saved deck from the Codex MSIX redirected AppData cache on normal Windows startup; preserve source files and existing user cards. Deliberately cleared decks stay cleared.
- Add an explicit recovery helper that can be launched through the native Windows desktop to avoid inheriting the launcher’s redirected filesystem view.

## 0.9.1 — Local desktop build

- Read saved cards directly from the verified deck path on each deck refresh.
- Treat read/format failures as visible errors, never as an empty deck; block saves from replacing unreadable data.
- Retry failed reads without caching an empty result, accept Windows UTF-8 BOM files, and expose the storage path in the deck.
- Verify persisted and displayed card counts in packaged diagnostics.

## 0.9.0 — Local desktop build

- Create reviewed vocabulary cards from selected expressions using the shared local Qwen model, with concise contextual meanings and usage notes.
- Retain the actual conversation example, translation and nearby original dialogue separately from AI explanations and personal notes.
- Browse compact expression rows with pronunciation, meaning, example and notes; open a separate card editor for full context.
- Practise understanding or recalling an expression in its sentence; preserve existing sentence cards and scheduling.
- Reuse bounded session drafts, prevent overlapping model work, and keep browsing/practice inference-free. Existing 1,000-card / 2 MB text quotas remain.

## 0.8.0 — Local desktop build

- Consolidate the reviewed UX: one auto-scroll control and one Play/Stop replay button, with playback completion resetting the action.
- Hide empty same-language translations and retain review reasons beside the route.
- Show selected speech and available original dialogue directly in Meaning & context.
- Show cancellation only while explaining; omit repeated introductions and empty result sections.
- Move occasional transcript tools to More; preserve the separate reviewed Save to deck popup.

## 0.7.2 — Local desktop build

- Track per-sentence review lifecycle, including unchanged, skipped, and failed outcomes; show the state next to the translation in details.
- Preserve selection and save confirmation during metadata-only updates.
- Pause auto-scroll only for deliberate movement away from the bottom; add Resume live.
- Keep follow enabled during new subtitles, revisions, resize and automatic scrollbar actions.

## 0.7.1 — 2026-10-18

### Sentence learning experience
- Separate original speech, pronunciation, translation, and highlighted first/current history into compact sections.
- Fix vertical stretching: growing the panel adds space below the content instead of between its lines.
- Keep Meaning & context on its own page; explanations run only on explicit request.
- Open Save to deck as a separate reviewed popup. Edited deck meanings do not overwrite session translations; live updates invalidate stale save reviews.

### Conversation and controls
- Compact navigation, a direct audio-device dropdown, a noise-threshold sliders control, inverted CC visibility states, and one dynamic sun/moon theme action.
- Keep conversation text aligned with and without refinement markers; preserve text copying and selection during background updates.

### Local inference and learning
- Fast NLLB, context-aware local Qwen, and fast-plus-local-review translation modes share bounded runtime ownership.
- Automatic review preserves original speech and the first translation, updates the session meaning, and marks AI refinement without claiming verified correctness.
- Local selected-phrase explanations, reviewed text-only cards, and lightweight practice; no new model is required.
- Use original transcripts and bounded original context for analysis; serialize local model tasks and reuse session caches.

### Verification
- 148 automated tests pass, including section geometry at multiple panel heights, stale-save handling, model ownership, copying, and review preservation.
- Native Windows previews and packaged/installed offline smoke checks pass.
- Existing local model presence is checked. GPU inference was not rebenchmarked for this UI release.

This release consolidates the unpublished 0.3.x–0.7.0 development updates since the previous GitHub snapshot. Model weights and personal runtime data are not included.
# 0.24.0 — Practice variety

- Previously unpracticed conversation cards now use the new-card allowance, alongside generated sentences.
- Topic decks cover food/shopping, travel, work/study, everyday conversation, and feelings/relationships. Organize cards explicitly uses the local assistant; categories remain editable and manual assignments are preserved.
- Extra practice and Keep practicing allow further batches beyond the daily new-card target. Batches avoid cards already selected during the current deck visit.
- All-topic new-card selection rotates categories. Existing review dates, notes, recordings, and saved content remain intact.
