# Upstream fork & supply-chain audit — BlendVoice / Freefall

Audit date: 2026-12-18 → 2026-12-22 (this checkout is current as of the last
commit on the `blendvoice` branch).

## 1. What was forked

- **Upstream:** Freefall (`https://github.com/walidboulanouar/freefall`), MIT.
- **Pinned commit:** `67d375713405aab12cea4bc5eadab121d822af71`
- **Branch:** `blendvoice` (nothing upstream is force-pushed or rewritten; the
  `upstream` remote keeps the original history).
- BlendVoice's own code lives in `src/blendvoice/` and reused Freefall pieces
  where indicated: the Windows input backend (`WindowsBackend`, `OSEvent`),
  the input monitor (`UserInputMonitor`) and the kill switch. Everything else
  is a clean-room implementation on top of the same small, audited surfaces.

## 2. What was audited (source review, not just diff stat)

- **Outbound network from BlendVoice code:**
  - Model requests go ONLY to `https://api.deepseek.com` (the default base
    URL). A custom base URL is possible, and in that case the DeepSeek key is
    deliberately NOT sent (a separate `BLENDVOICE_API_KEY` is required) so the
    key can never leak to another host. (`src/blendvoice/model_adapter.py`)
  - Helper (`helper/blendvoice_helper.py`): no network at all.
  - Voice pipeline: speech-to-text runs locally (faster-whisper, model
    downloaded from Hugging Face on first use when enabled); no speech is
    uploaded.
- **Telemetry:** BlendVoice writes only local record files
  (`~/.blendvoice/runs/*/events.jsonl` + screenshots) and a local budget
  ledger; there is no telemetry server, no phone-home, no update checker in
  BlendVoice code.
- **API keys:** read from environment variables only (`DEEPSEEK_API_KEY`,
  `BLENDVOICE_API_KEY`, `BLENDVOICE_BASE_URL`, ...). Never stored in repo,
  never displayed. Redacted in error messages.
- **Install scripts:** the only install script upstream is macOS-specific
  (`scripts/install.sh`); BlendVoice ships Windows `requirements.txt`,
  `start.bat` and `start.ps1` (no curl-to-shell, no registry edits, no
  admin-needed operations).
- **Dependencies:** pinned in `requirements.txt` (Pillow, mss, numpy,
  psutil, httpx, pywin32, sounddevice, faster-whisper). All are common
  MIT/BSD/Apache libraries; no build step that executes untrusted code at
  install time beyond pip's normal wheel installation.

## 3. The read-only Blender helper (optional)

`helper/blendvoice_helper.py` is launched with Blender (`--python ...`) when
the user opts in. It is read-only by construction:

- It contains no operator that modifies the scene and no `exec`/`eval`;
- It runs on Blender's main thread inside a modal-operator timer (the 2.79
  equivalent of `bpy.app.timers`) and writes one small JSON status file to the
  temp dir (or `BLENDVOICE_STATUS_FILE`);
- It reports: version, filepath, dirty flag, mode (OBJECT/EDIT_MESH), active
  object + material diffuse hex colours, selection, dimensions, editor
  rectangles, render shading and the 3D cursor position;
- The app keeps working without it (screenshot-only fallback).

## 4. What BlendVoice refuses to do (design invariants)

- No terminal, no Python console in Blender, no add-on installation.
- No input is ever sent unless the Blender window is foreground and the user
  is not holding the mouse/keyboard in Blender.
- Deleting everything, quitting/loading with unsaved changes, overwriting a
  file — always ask the user first.
- The Windows key, Alt+Tab and Ctrl+Alt+Del are blocked outright.
- No passwords, no system settings, no filenames/paths in the action schema or
  API (there is no file-writing action at all).

## 5. Re-verification

The audit checklist in `review/checkpoint-1.md` records results per phase. Each
release re-runs: `python -m blendvoice --check`, the unit suite
(`pytest tests/test_blendvoice.py`), and a clean-slate scripted end-to-end run
in real Blender 2.79.