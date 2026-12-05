# Nova — your personal AI voice assistant

**Nova** is a personal AI voice assistant built by [Weblitex](https://weblitex.com) (Umerkot, Sindh, Pakistan). It helps you get everyday work done on your own Windows PC — with your voice, in your language.

> **Preview status:** this repository currently ships the **Nova v0.1.0 Preview** — the CLI core only. The full GUI voice agent (voice orb, avatar, live voice chat) is the next phase (P1) and is not in this release yet.

## What's in the preview

The preview is a Windows ZIP (`nova-windows-preview.zip`, 25 files) containing our own Nova v2 core:

- `nova_v2/` — the core: `brain.py`, `cli.py`, `daily.py`, `memory.py`, `tasks.py`, `team.py`
- `tests/` — automated tests for the core (`test_nova_v2.py`)
- `run.bat` — one-click launcher
- `SETUP.md` and `SETUP-ROMAN-URDU.md` — setup guides (English + Roman Urdu)
- `logo/` — Nova logo (PNG + SVG variants)
- `LICENSE` — MIT licence

## Requirements

- Windows 10 or 11
- Python 3.12

## Quick start

1. Download `nova-windows-preview.zip` from the [latest release](../../releases/latest).
2. Extract it anywhere on your PC.
3. Double-click `run.bat` and follow the on-screen steps.
4. Full details are in `SETUP.md` (or `SETUP-ROMAN-URDU.md` for Roman Urdu).

You will need your own free Google Gemini API key — Nova never ships with a key, and your key stays on your own PC.

## Honest limits

- **Nova cannot power on a fully-off PC by voice.** No software can do that — the PC must already be on.
- **Gemini free tier has limits.** Nova uses the Google Gemini free API, which has daily/request limits. It is **not unlimited** — never believe a claim that it is.
- Nova can only do what its built-in tools cover. The preview is the CLI core; the full voice GUI agent is coming in P1.
- Nova is free and open source (MIT). Your data stays on your machine.

## Roadmap

- **v0.1.0 Preview (this release)** — CLI core, tests, launcher, setup guides.
- **P1 — Full GUI voice agent** — voice orb, avatar, live voice chat, daily research & reports.

## Licence

MIT — see `LICENSE`.

## About

Nova is a product of **Weblitex** — web development & AI services, Umerkot, Pakistan.
Website: https://weblitex.com
