# GrammAI for Windows

## Install and launch

Download and run `GrammAI-Setup-<version>.exe` from the [latest release](https://github.com/androschen/grammai/releases/latest). This per-user installer creates a Start menu
entry, an optional desktop shortcut, and an uninstaller. No administrator rights,
Python installation, terminal, or repository checkout are needed to run the app.
This release is unsigned; Windows can identify the publisher as unknown.

Alternatively, download and extract `GrammAI-Portable-<version>.zip`, keep the entire
extracted `GrammAI` directory together, and launch `GrammAI.exe`. Its `_internal` directory contains the bundled runtime and DLLs.
Copying only the exe will not work.

Launching again activates the existing instance. Closing the main window hides
it to the tray when available; choose Quit GrammAI to stop capture and workers.

## Sentence details

**Settings > Translation > Advanced** includes a comparison of NLLB and local Qwen.
It compares source text locally using already installed models. Live translation uses the selected Fast, Context-aware, or Fast + review mode. Stop live subtitles before running the comparison. Manual
ratings and custom text remain in RAM only and are cleared when the window closes.

Details opens a resizable panel beside history. Select another sentence to switch
without dismissing a dialog. On narrow screens, use the inline Back action to return to conversation history.

Original speech and its pronunciation appear above the translation card. One Play/Stop control replays the audio; speed and recheck tools are nearby. Edit transcript reveals the
editor and language choices. Compare original highlights changed wording.
Recheck suggestions still require Apply revision; revisions never claim verified
accuracy. Meaning & context presents analysis as readable sections.

## Models, preferences and updates

Model weights are deliberately excluded from the installer. Existing preferences
and explicitly configured external model paths are reused. For this development
machine, the build's `--register-models` option records the existing model folder
in `%LOCALAPPDATA%\GrammAI\model-locations.json`; this personal path is never
included in the distributed app. Existing models stay in their current location,
so keep that folder or configure replacement paths before deleting it.

New managed GPU/context assets go under `%LOCALAPPDATA%\GrammAI\models` in the
packaged app. Shared Whisper/Hugging Face and existing NLLB caches are reused.
First model setup requires an internet connection; cached inference stays local.
Updating or uninstalling the app preserves preferences, model files and existing
saved phrases. The installer replaces application files only. Session history
and audio buffers stay temporary.

Diagnostics are bounded under `%LOCALAPPDATA%\GrammAI\logs`; `startup.log`
captures early loading errors and `grammai.log` records unexpected exceptions.

## Build

Build on Windows with Python 3.14 and the application's requirements installed.
Install `requirements-build.txt`, then install Inno Setup 6 and put ISCC.exe on
PATH (or use its normal installation location). Build tools may also live under
the ignored `.build-tools/python` and `.build-tools/inno` folders.

```powershell
python -m scripts.build_windows --installer
```

Use `--register-models` only on your own development machine when switching to
the packaged app. Each build uses a fresh staging folder to avoid Windows/OneDrive locks on old
test bundles. The staging path is recorded in ignored `build/latest-bundle.txt`.
The build performs library discovery offline, bundles the
required runtime libraries, generates the Windows icon, and excludes model and
personal-data directories. No online service, API credentials or recordings are
included. Version fields are in `core/version.py`, `packaging/version.txt`, and
`packaging/installer.iss`; update them together for a release.

The executable supports an offline, no-capture packaging check:

```powershell
<extracted-folder>\GrammAI\GrammAI.exe --smoke-test --smoke-report=C:\Temp\grammai-check.json
```

Add `--verify-models` to additionally load existing Vulkan speech/context models
and translate a synthetic greeting with the existing NLLB cache. It performs no
model downloads and exits after closing the owned servers. It requires those
models to have been set up first. This is not a substitute for testing WASAPI
capture, click-through overlay behavior and hardware drivers on a clean PC.

## Release versioning

Version values are synchronized in `core/version.py`, `packaging/version.txt`, and `packaging/installer.iss`. Build the installer and portable archive with `python -m scripts.build_windows --installer`. These generated binaries and model weights are not committed to the repository. See `CHANGELOG.md` for release notes.

## Modular setup (local builds from 0.14.0)

New installations open **Your PC → Components → Ready**. Review model sizes and location, then choose **Install & test**. Setup verifies downloads and measures compatibility/speed before Start. Essential setup supports transcription without translation or the learning model.

Existing installations keep their configured files and skip onboarding. Open **Settings → Models → Setup assistant** to reconfigure, or **Manage components → Find installed models** to register recognized files in place. Import custom runtimes/models through Advanced. External originals are never removed by component cleanup.

Speech recognition, fast CPU translation and shared learning AI are separate components. Qwen weights are shared by contextual translation, explanations and reply suggestions. CPU and Vulkan runtimes are independent downloads. CUDA-specific packages are not included in this release.

Automatic mode may use an already installed CPU backup when GPU speech fails; smaller-model fallback can change accuracy. GPU preferred requires verified GPU allocation. Test setup reports speed on a bundled synthetic English sample, not a multilingual accuracy score. Pause translation and unload AI before component tests or file changes.

Component downloads can resume and require pinned checksums before activation. Repair restores the previous managed version on failure. Change location copies and verifies managed files before committing the new location; cards, recordings and external model files stay where they were. Review each model license before use; NLLB weights use CC-BY-NC-4.0.

## Speech model selection (local builds from 0.15.0)

Open **Settings → Models → Speech recognition**. A download icon marks missing components; a check marks installed files. The running label reflects live telemetry. Select a model, download if needed, then **Save changes**. Downloading does not switch models. Save pauses recognition while loading and testing the candidate; a failed test keeps the previous selection.

Turbo Q5 is about 574 MB, full large-v3 Q5 about 1.08 GB, and Qwen3-ASR-1.7B Q8 about 2.51 GB. Missing speech runtimes are additional downloads. These file sizes are not RAM/VRAM requirements. Qwen speech uses the separately pinned CrispASR community runtime and is experimental; the first Vulkan inference may spend extra time compiling shaders. CPU mode uses the same selected Qwen weights and can be substantially slower. The text Qwen3-4B model is separate.

### Clear model roles (0.15.1)

Settings > Models separates Live translation from AI refinement. Live translation chooses NLLB on CPU or the shared local Qwen model. Optional refinement reviews original speech and nearby dialogue; choose history only or history plus the currently displayed subtitle. When Qwen already translates live with context, an additional review pass is disabled to avoid competing for the same runtime.

Hover, focus, or click the info icon beside Sentence to see the models actually used, CPU/GPU backend, refinement result, and any fallback. Existing sentences retain their own metadata when settings change. Missing legacy metadata is reported as not recorded rather than inferred from current settings. Installed Whisper base cache files are reused in place; no duplicate download is required.

### New PC setup (0.15.4)

GrammAI opens setup for an empty profile and when required model files are missing, including copied preferences from another PC. Choose Recommended or Essential, review components, then Install & test. Start is enabled only after the compatibility check succeeds. Models, runtimes, and learning AI can also be downloaded from Settings > Models without editing file paths.

For NVIDIA, AMD, or Intel hardware, a display adapter name is only a recommendation; the Vulkan runtime must confirm GPU model allocation. CPU only intentionally keeps speech on CPU. Use GPU switches the draft to GPU preferred; Save changes tests acceleration before applying it. Automatic can use an installed CPU backup and displays the reason. NLLB live translation still runs on CPU independently of GPU speech recognition.

### Manage models (0.16.0)

Settings > Models groups choices into Transcription, Translation and Learning assistant. Downloading installs missing runtimes together with the model; shared Qwen weights are stored once. Save changes applies model selections after the existing compatibility checks.

Open Manage models for categorized disk usage, verification and deletion. Not downloaded means no matching files were detected, Incomplete means required files or sizes do not match, and Files detected is not a compatibility or GPU claim. Verify runs a checksum check in the background. Actual processing is shown by running telemetry in Models settings.

Selected models cannot be deleted until their features are switched or disabled and saved. Supporting runtimes stay protected while installed models depend on them. Disconnect removes an external file from GrammAI's catalog without deleting the original. Supporting runtimes and Advanced expose repair, import and location tools. Cards, recordings and preferences are separate from model storage.

### Friendly first-run setup (0.17.0)

The Windows installer installs the app first. Its welcome page includes install location and desktop-shortcut controls; Install & open launches GrammAI after installation. Silent updates retain the existing no-auto-launch behavior.

On first launch, choose Transcription, optional Subtitle translation and optional Learning assistant. Recommended uses hardware detection as a suggestion; Small download keeps compact CPU speech and lets you add learning later. Advanced setup contains processing, speech model, backup and location controls. Download & test starts only the selected features and required shared runtimes; it checks existing files first.

Download progress is grouped by feature. Retry resumes partial downloads where the server supports it; Cancel retains saved bytes. Set up learning later stops the current operation safely, keeps the partial Qwen download, and downloads/tests the remaining choices. GPU test failures can be retried explicitly on CPU. Start GrammAI enables only after successful testing; the Ready page reports the backend actually tested. Device names and completed downloads alone do not confirm GPU compatibility or conversation accuracy.

### Storage and learning backups (0.18.0)

Settings > Storage separates saved recordings, learning cards and model files. The quota gauge distinguishes recordings referenced by cards from unused files. Quota edits take effect with Save changes; at capacity, existing recordings stay and new cards can be saved without audio.

Clean up opens a preview. Confirmation re-reads current card references and removes only unchanged, reviewed unused clips. Cards and linked audio stay. RAM-only replay, benchmark summaries and explicit card deletion are under Advanced. Deleting cards here retains the recordings for a separate cleanup review.

Back up creates a local ZIP containing phrases.json, a versioned manifest with checksums, and each linked available recording once. Models, preferences and unused recordings are excluded. Missing recordings are reported. To restore manually with GrammAI closed, preserve your existing data first, then copy phrases.json and audio/ from the archive into the app data folder; this replaces the deck rather than merging it. There is no automatic restore operation in this version.

Model-size scans include managed components, recognized legacy/cache locations and configured external files. Shared/hardlinked files are counted once; downloaded/partial files retained for resume are listed separately. Size scans are bounded and partial results are marked. Manage models opens the existing per-model management page.


### Language speech profiles (0.19.0 local build)

Open Settings > Models > Transcription and enable Different models by language.
Each source language and Auto / mixed has an installed-only model picker. All rows
start with the current shared selection; no model is downloaded or copied.
Save changes applies assignments; the active candidate is tested when changed.
Switching source language finishes the current utterance, releases the old speech
model and loads the saved assignment. Auto, Auto trio and Auto four all use the
single Auto / mixed assignment; detected words do not trigger model reloads.

Inactive-language edits do not restart live inference. Missing profile files use
the shared model where available, with the fallback reason in live Models status.
If neither model can load, recognition stops with guidance instead of downloading.
A saved enabled profile protects its model in Manage models. Translation and
learning continue sharing their separately selected models. The existing setup
sample checks compatibility/speed only; it does not rank accuracy by language.

## Personal dictionary

Learning deck opens on Dictionary. Select a saved expression to read its meaning,
pronunciation, conversation examples, original recordings and notes. Saved cards
retains the existing card editor. Select text in a conversation or saved sentence,
right-click and choose Create learning card (local AI). The save popup can add the
sentence to an existing meaning or save a separate meaning. Check the draft before
saving. Adding an example keeps the original meaning and practice schedule.

Practice words reviews due expressions and shows additional conversation examples
after Reveal. Browsing uses saved data only; preparing a card or asking the learning
assistant explicitly uses local Qwen. Original recordings are reused, not copied.
Dictionary examples live in the existing phrases.json and are included in Storage
> Back up deck, with the existing card/text/audio limits.

Words from existing saved word-by-word breakdowns appear in Dictionary automatically.
These are suggestions linked to the original cards; no new inference or cards are
created when browsing. Use Add to practice on a word to retain it independently,
write word-specific notes and schedule practice. The sentence card stays unchanged.

## Daily practice reminders

Settings → Learning includes Daily practice reminder, your PC-local time, Send test,
and optional Start with Windows. Both reminders and startup are off by default.
Save changes to apply; Send test previews a native Windows notification.

GrammAI must be running, including in its tray. No model or network request is used.
A reminder is attempted once per local day when cards are due, unless you already
practiced that day. Missed times expire after 15 minutes; older days are not replayed.
Click the banner or its action to open up to five due cards. An existing practice
session is preserved. Skip does not count as practice; grading a revealed card does.
Windows notification settings and Do Not Disturb determine whether a banner appears.
The notification is silent and expires from Notification Center after two hours.

The installer registers the app identity and `grammai://practice` protocol
for [native Windows toast activation](https://learn.microsoft.com/en-us/windows/win32/shell/enable-desktop-toast-with-appusermodelid).
Startup is per-user and opens the tray without starting speech inference. Uninstall
removes the notification registration and optional startup entry; learning data stays.

## Topic decks and fresh practice sentences

Open **Learning deck > Practice** and choose All decks or a topic. The default session mixes up to **3 new cards per day** with **7 due reviews**. New introductions share one daily allowance across decks and languages; Skip does not change a card or consume that allowance. Again and Remembered keep the existing spaced review schedule. Change the limits under **Settings > Learning**.

Existing conversation cards stay in **My conversations**. In Saved cards, select a card, choose its deck and optional situation, and click the category save icon. Moving a card preserves notes, recordings and review dates.

Choose **Add sentences**, select a learning language and meaning language, describe a situation, then click **Prepare 5 sentences**. This explicitly runs the installed local learning model; browsing does not run inference or download models. If live context translation owns the model, pause with the existing header control first. Review and edit the AI drafts, check the ones you want, and add them. Exact repeated sentences are skipped. Generated examples are marked as AI practice and never claim to have original conversation audio. Editing a draft clears its old breakdown; request a fresh explanation in card details if needed.

## Daily goals and reminder visibility

Practice shows today’s unique-card total, new/review counts, weekly goal markers and your goal streak. Again and Remembered both count after Reveal. Skip, opening a card, and repeated ratings of the same card on one local day do not add another card. The daily goal defaults to five and is separate from the session new/review limits.

Settings → Learning lets you set the daily goal and choose whether reminders skip completed goals. One review no longer silences the day’s reminder. Status shows the next reminder or the reason it was skipped; delivery failures are visible and do not claim a successful notification. Windows Do Not Disturb may hide banners. GrammAI must remain running, including in its tray, and reminders expire 15 minutes after the configured time.

Daily tracking starts with this version; old last-review timestamps are not reconstructed into invented daily totals or streaks. Progress is saved locally in `%LOCALAPPDATA%\GrammAI\practice-progress.json`, persists across restarts/updates, and survives deleting cards. Review receipts in saved cards recover interrupted progress writes. Streaks require the daily goal; an unfinished current day keeps yesterday’s streak until the day is missed. No model runs for counting or reminders.
