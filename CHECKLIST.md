# TTS Reader Tool — Build Checklist

A local text-to-speech tool that reads text aloud. Select text and press a hotkey,
or draw a box on screen to OCR and read non-selectable text.

**Engines:** Kokoro (desktop GPU) | Piper (laptop CPU)
**Python:** 3.12 (not 3.14 — Kokoro doesn't support it yet)
**Hotkeys:** Ctrl+Alt+R (read selected), Ctrl+Alt+O (OCR region), Escape (stop)

---

## Phase 0: Project Setup
- [x] Create folder structure (`tts-reader/`, `voices/`)
- [x] Create this CHECKLIST.md
- [x] Create `.gitignore` (exclude models, cache, venv)
- [x] Initialize git repo

## Phase 1: Core Read-Aloud (Kokoro)
- [x] Create `tts_reader.py` with configuration section, logging, sound feedback
- [x] Load Kokoro TTS engine at startup
- [x] Implement Ctrl+Alt+R: grab selected text via clipboard
- [x] Implement streaming audio playback via sounddevice
- [x] Implement Escape to stop speaking mid-sentence
- [x] Test: select text in Notepad, press Ctrl+Alt+R, hear it spoken

## Phase 2: System Tray + Launcher
- [x] Add system tray icon (green=ready, blue=speaking, yellow=processing)
- [x] Add tray menu (quit)
- [x] Create `run_tts_reader.bat` (Admin elevation, uses `py -3.12`)
- [x] Test: launch via batch file, verify tray icon works

## Phase 3: OCR Mode (Screen Region)
- [x] Implement tkinter fullscreen overlay (dimmed, crosshair cursor)
- [x] Implement drag-to-select rectangle (red outline)
- [x] Implement screenshot capture of selected region
- [x] Implement OCR via winocr (Windows built-in OCR)
- [x] Wire up: Ctrl+Alt+O → overlay → drag → screenshot → OCR → speak
- [x] Test: OCR text from an image or document

## Phase 4: Piper Engine (Laptop Support)
- [x] Add Piper TTS engine wrapper (same interface as Kokoro)
- [x] Add auto-download for Piper voice models from HuggingFace
- [ ] Test: switch TTS_ENGINE to "piper", verify it works without GPU (needs laptop)

## Phase 5: Documentation
- [x] Write README.md (setup for desktop + laptop, usage, troubleshooting)
- [x] Final update to this checklist

---

## Known Bugs

- [x] **OCR doesn't work on secondary monitor** — `pyautogui.screenshot()` only captures the primary monitor (known upstream limitation). Fix: replaced with `mss` library which uses Windows GDI directly and works on all monitors. Also upgraded DPI awareness to per-monitor v2. Tested and working.

---

## Status: Ready for live testing

All code is written and dependencies are installed. Kokoro engine loads
successfully and generates audio. Remaining items are live tests that
require running the full tool interactively (with Administrator privileges
for global hotkeys).

**To test:** Double-click `run_tts_reader.bat` or run `py -3.12 tts_reader.py`
as Administrator.

---

## Setup Requirements

### Desktop (Kokoro — needs GPU)
1. Install Python 3.12: `py install 3.12`
2. `py -3.12 -m pip install torch --index-url https://download.pytorch.org/whl/cu128`
3. `py -3.12 -m pip install kokoro>=0.9.4 soundfile sounddevice numpy pyperclip pyautogui pynput mss pystray Pillow winocr winrt-Windows.Media.Control`
4. espeak-ng is bundled with kokoro's `espeakng-loader` package (no separate install needed)

### Laptop (Piper — CPU only)
1. Install Python 3.12: `py install 3.12`
2. `py -3.12 -m pip install piper-tts sounddevice numpy pyperclip pyautogui pynput mss pystray Pillow winocr winrt-Windows.Media.Control`
3. Change `TTS_ENGINE = "piper"` at top of `tts_reader.py`
4. Voice model auto-downloads on first run

---

## Architecture Notes
- Single-file script (`tts_reader.py`) — matches dictation tool pattern
- Engine abstraction: both Kokoro and Piper yield float32 numpy audio chunks
- Playback streams chunks as they arrive (no waiting for full generation)
- Models excluded from git — Kokoro auto-downloads via HuggingFace, Piper auto-downloads at startup
- Change `TTS_ENGINE = "piper"` at top of file for laptop use

---

## 2026-12-05 model review: stay on Kokoro (Phonon 31m tested and not adopted)

**Decision (Simon, 2026-12-05): keep Kokoro as the only engine**, and fix its weak spot (number and unit formats) with a text-rewrite pass, now done (see below). Phonon 31m sounded somewhat more natural, but it garbles acronyms, file names and unit abbreviations ("GW" → "kilowatts"). That is built into the model (it has no pronunciation dictionary), whereas Kokoro's number problems can be fixed reliably with rules. Revisit Phonon later, e.g. if a new version adds a pronunciation dictionary; the test harness is kept in `D:/Agent work/_One-off/2026_12_05 TTS listening test/` (`make_clips.py` + `listen_template.html`; rerun to rebuild clips and page). Also decided: no Chinese reading needed for now; default listening speed lowered 2.25× → **1.5×** (config.json).

What was proposed before the test (kept for the record):

Proposal:
- Adopt **Phonon 31m English** (`gradium/phonon-31m-en`, Gradium, released 2026-10-20, Apache-2.0, 31M params, 64 MB q8 file) as the default engine on **all** machines: desktop, work MacBook and laptops. Kokoro stays as a one-line fallback setting for ~2 weeks only, then it is deleted. Phonon would also replace Piper on the laptops, so the long-untested Piper item becomes moot.
- Why: in independent blind voting it is preferred to Kokoro (Artificial Analysis open-weights arena: Phonon 1105 ±13 vs Kokoro 1060 ±10, about a 56% win rate). It is much better at reading numbers, times, units, URLs and version strings (Gradium's hard-sentence test, 500 sentences: 1.7% word error rate vs Kokoro's 3.5%; Kokoro reads "9:30 to 11:30" as "nine point three…"). It is far faster on CPU (Gradium, M5 CPU with 4 threads: 30× realtime with 7 ms to first audio, vs Kokoro's 11× and 517 ms). It streams. It has 13 British voices (7 female: Maeve, Freya, Pippa, Elodie-Rose, Imogen, Lottie, Bryony).
- Side benefits: no PyTorch, because the runtime is Rust exposed through `pip install ptts`, with Windows x64, macOS arm64 and Linux wheels for any CPython ≥3.9. That removes the Python 3.12 cap, the 2+ GB torch/CUDA install, the winrt-before-torch DLL gotcha, the GPU-driver-crash exposure, and the per-platform `kokoro_device` setting. One engine everywhere.
- Caveats: it is only ~7 weeks old. Most numbers are Gradium's own; the arena Elo is the independent one. On the Hugging Face Open TTS Leaderboard (2026-09-30, before Phonon), Kokoro is #1 of 29 on English word error rate, so Kokoro is no slouch at intelligibility. Thread-safety is undocumented. A stream is stopped by leaving its `with` block, which "waits for its workers", so Esc latency must be tested. Phonon 31m is English only (40m multilingual is CC BY-NC, fine for personal use). Linux/Windows wheels need an AVX2 CPU (x86-64-v3).

Ruled out (2026-12-05):
- Fish Audio Drama 3 (#1 in the arena, 1281): 35B mixture-of-experts, ~48 GB GPU.
- Voxtral TTS (Mistral, 1094): 4B, needs ≥16 GB, CC BY-NC.
- Fish Audio S2 Pro (1107): ~5B, 0.4× realtime even on an H200.
- Breeze TTS 2 (1229): Linux/Docker only, only ~3× realtime on an H100 (likely below the 2.25× listening speed on a 5080), no preset voices.
- Pocket TTS (Kyutai): 1.19× realtime on CPU, which can't keep up at 2.25×.
- Qwen3-TTS 0.6B/1.7B: fast on GPU and Apache-licensed, but mid-pack word error rate and effectively GPU-only. Only relevant for Chinese, which isn't needed.

Ming-3.0-tts-0.5B, ruled out by Simon after a closer look (Ant Group / inclusionAI). Not tested.
- Dates: weights uploaded to HF 2026-09-22, GitHub repo and public launch 2026-10-19, last updated 2026-11-19. MIT licence. Arena Elo 1180, the best of anything that fits the GPU. Built-in voices include only one British voice, UK_George (male); a British female would mean cloning a ~6 s clip or describing the voice in text.
- Why the old pins: it is research code (custom `modeling_bailingmm.py` from Ant's Ming-omni family) written against transformers 4.46.3 internals. On transformers 5 it fails *silently*: the stop signal never fires and it babbles ("What? What? …"); torch ≥2.10 breaks its audio decoder. A community fix (PR #16, 2026-11-02) is still unmerged. torch 2.6 is just their H800 test environment and has no RTX 50-series kernels; a tester got it running on Windows 11 + RTX 5090 by swapping in torch 2.7.1 cu128 (PR #3). It would need its own venv.
- Concerns for a reader tool: no published speed on any consumer GPU; no streaming in the official pipeline (it synthesises ~24-word chunks whole); open long-text bugs: audio getting muffled toward ~10 s chunk ends (#24, reproduced with official code on Windows + RTX 5070), cut-offs at a 512-position cache limit (#10), multi-second silences (#11). GPU-only, so the Mac would still need Phonon (two engines kept forever).
- Revisit only if the long-text bugs are fixed, a streaming path and consumer-GPU speed figures appear, and Phonon turns out disappointing.

Listening test (one round; Kokoro `bf_lily` vs Simon's pick of 7 Phonon British voices, generated at 1×, sped up in the browser):
- Result: Simon picked Maeve. Phonon won 3 passages (numbers, long prose, bullet list), Kokoro won 1 (technical: acronyms, file names), 1 tie (names: both poor). Simon: "much closer than I thought". Whisper transcripts of the 1× clips: Phonon garbles letter sequences ("TTS" → "ttnts", "ptts" → "pts", "xn" → "xxxn", "NEM" → "NNEM", "CUDA" → "QGa") and units ("GW" → "kilowatts", "MW" → "milliwatts", "/MWh" skipped). Its model card says it has no pronunciation dictionary, so this is structural. Kokoro reads letters reliably (dictionary-based pronunciation) but mangles number formats ("-$42.10" loses the minus, "Version 3.10" → "3.1", phone number grouped wrongly). Speed: Phonon ~15–20× real time on CPU with 20–30 ms to first audio; Kokoro ~85–100× on GPU with 0.2 s. Stopping a Phonon stream takes ~65 ms. Also 2.25× was too fast for these dense test passages.

Done after the decision (2026-12-05):
- [x] `normalize_for_speech()` in tts_reader.py, run on all text in `speak_text`. It rewrites the formats Kokoro's pronunciation front end (misaki) misreads, all checked by printing Kokoro's phonemes: minus signs ("-3 degrees" was read as just "degrees"), decimals with trailing zeros ("3.10" → "three point one"), "$14,800/MWh" (lost "thousand" and "dollars"), "7:00 pm" ("seven zero zero"), "$1.5bn", phone numbers (read digit by digit), number ranges ("10–20" → "10 to 20"), and energy/tech units after a number (MW, GWh, kHz, °C…). Rules only fire next to a number, so ISO dates, COVID-19, x86-64, IP addresses and section numbers are untouched (tested). Verified end to end: Whisper now transcribes the numbers passage word for word.
- [x] Pacing: `clean_text_for_speech` keeps one line per list item or heading, and `generate_audio_chunks` adds a silence between lines (`LINE_PAUSE_S` 0.25 s) and between paragraphs (`PARAGRAPH_PAUSE_S` 0.5 s), at 1× before the speed-up. Bullet markers ("- ", "• ", "1. ") are dropped, and sentences wrapped across lines (PDF/OCR: a line with no closing punctuation followed by a lowercase line) are rejoined instead of getting a period mid-sentence.
- [x] PDF/OCR paragraphs (2026-12-05): line cleanup now works per block (blocks are separated by blank lines). A block with no bullet markers where any line carries on in lowercase, or ends on a word like "the"/"of", is treated as prose, and all its lines are joined, including wraps just before a capitalised word ("…National Electricity / Market are…"), which Simon heard as a wrong full stop in the listening check.
- [x] Listening check 2026-12-05 (Before = commit 78ac15b vs After, bf_lily at 1.5×, page `normalizer.html` in the _One-off test folder): market numbers, technical answer, contact details and the must-not-change passage all "after sounds right". The bullet list was fine apart from the heading "Next steps." having slightly odd intonation (Simon: "it's okay"). The PDF paragraph missed its first line break, now fixed (above).
- [x] 2026-12-05 (later): the rewriting rules moved to a shared module, `vendor/speech_text.py` (canonical copy in `shared-core`), so the market-brief audio uses the same rules. Reader changes: am/pm is now written "AM"/"PM", because Kokoro sometimes read lower-case "am" as the word; a full stop after "7am." is no longer lost; a range at the end of a sentence ("3-5.") is now read "3 to 5"; currency prefixes ("A$1,900" → "1,900 Australian dollars"), "50k", "30x", and VIX/KOSPI/EBITDA as words now apply here too. Checked: the six listening-check passages rewrite identically apart from AM/PM. (`_One-off/2026_12_05 TTS listening test/make_normalizer_clips.py` pulls functions out of tts_reader.py by text markers and would need updating to rerun.)
- [ ] Simon: re-listen to the PDF passage on the check page, then a live check in the tool at 1.5×.
- [x] File names, web addresses, emails and version numbers (2026-12-05). Kokoro reads their parts fine but treats every "." as a sentence break ("tts_reader.py" → "TTS Reader, pi"), drops the "point" in "v2.1", and reads "3.12" as "three point one two". Now: "tts reader dot py", "github dot com slash gradium A I slash xn ptts" (no "https://", query strings dropped), "me at x dot co dot U K", "Python 3 point 12", "py dash 3 point 12". ALL-CAPS names of 5+ letters are lowercased so "README"/"CHECKLIST" aren't spelled out letter by letter; two-letter domain endings ("au", "uk", "io") and "ai" are spelled out.

Sources: Artificial Analysis open-weights arena (live, read 2026-12-05); HF Open TTS Leaderboard blog (2026-09-30, huggingface.co/blog/open-tts-leaderboard); gradium.ai/blog/release-phonon-open-weight; github.com/gradium-ai/xn-ptts (ptts-pyo3 README); huggingface.co/gradium/phonon-voices; PyPI `ptts` 0.8.1.
