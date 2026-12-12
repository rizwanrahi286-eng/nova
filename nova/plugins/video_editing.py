"""Video editing plugin — turn a topic into a scene/beat plan + voiceover script.

Source of the workflow (ideas + behaviour only — no code copied):
    ECC (affaan-m/ECC, MIT License) — `skills/video-editing/SKILL.md`
    (https://github.com/affaan-m/ECC)
    The ECC skill's thesis: edit, don't generate — structure before
    style, FFmpeg for deterministic cuts, Remotion for programmable
    composition, generated assets only where footage doesn't exist,
    taste is the last (human) layer; plus the platform reframe table
    (YouTube 16:9, TikTok/Reels 9:16, Instagram 1:1, X 16:9/1:1).

This file is Nova's own original implementation of that workflow,
adapted to OUR verified video pipeline: Remotion compositions +
FFmpeg cuts, voiceover with Piper (Roman Urdu, voice "fasih") or
Kokoro (English, voice "af_heart") at ~150-160 words per minute,
music fresh for every video, loudnorm -16 LUFS, 1080x1920 for reels.
It drafts the plan and the script — it does NOT render video (the
render runs on the user's laptop) and it never claims a video exists
until one is actually rendered. No Veo, no prompt-to-video, no
invented facts about the topic.
"""

from __future__ import annotations

import math

PLUGIN = {
    "name": "video_editing",
    "description": (
        "Plan a video from a topic: scene/beat plan with timestamps, a "
        "voiceover script written for the ear, and platform reframes. "
        "Follows our verified pipeline — Remotion + FFmpeg cuts, Piper "
        "(Roman Urdu) or Kokoro (English) voiceover at ~150 words/min, "
        "fresh music each video. This drafts the plan and script only; "
        "it does not render video. Actions: plan, script, or reframe."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "plan | script | reframe",
                "enum": ["plan", "script", "reframe"],
            },
            "topic": {"type": "STRING",
                      "description": "Video topic, for plan/script"},
            "duration_seconds": {"type": "STRING",
                                 "description": "Target length in seconds "
                                                "(default 60)"},
            "format": {"type": "STRING",
                       "description": "reel (9:16) | youtube (16:9) | "
                                      "square (1:1); default reel"},
            "language": {"type": "STRING",
                         "description": "roman_urdu | english; default roman_urdu"},
            "platform": {"type": "STRING",
                         "description": "Platform to reframe for, for "
                                        "action=reframe: youtube | tiktok | "
                                        "instagram | x"},
        },
        "required": ["action"],
    },
    "tier": "extra",
    "brief": "Turn a topic into a scene/beat plan + voiceover script (Remotion/Piper/Kokoro pipeline).",
}

WPM = 150  # words per minute — our verified VO pace (~150-160 wpm)

_FORMATS = {
    "reel": ("9:16", "1080x1920", "TikTok / Instagram Reels / YouTube Shorts"),
    "youtube": ("16:9", "1920x1080", "YouTube"),
    "square": ("1:1", "1080x1080", "Instagram Feed"),
}

_PLATFORMS = {
    "youtube": ("16:9", "1920x1080", None),
    "tiktok": ("9:16", "1080x1920",
               'ffmpeg -i input.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920" vertical.mp4'),
    "instagram": ("1:1", "1080x1080",
                  'ffmpeg -i input.mp4 -vf "crop=ih:ih,scale=1080:1080" square.mp4'),
    "x": ("16:9 or 1:1", "1280x720 or 720x720", None),
}

_PIPELINE_NOTE = (
    "Pipeline (verified, ours): Remotion composition + FFmpeg cuts, "
    "voiceover Piper 'fasih' (Roman Urdu) or Kokoro 'af_heart' "
    "(English) at ~150 words/min, fresh music each video, loudnorm "
    "-16 LUFS. This plugin drafts the plan/script only — rendering "
    "happens on the laptop, and no video exists until it is rendered.")


def _parse_duration(raw: str) -> int:
    try:
        value = int(float(str(raw).strip()))
    except (TypeError, ValueError):
        return 60
    return max(15, min(600, value))


def _fmt_time(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def _beats(topic: str, duration: int, language: str = "roman_urdu") -> list[dict]:
    """Beat plan: hook (first 3s), content beats, CTA (last 5s).

    VO words per beat follow the 150 wpm pace so the script fits the
    runtime instead of overflowing it."""
    hook = 3
    cta = 5
    body = max(duration - hook - cta, 10)
    n_body = 3 if body < 90 else 4
    body_each = body // n_body
    if language == "english":
        hook_vo = f"{topic} — let's understand it clearly, step by step."
        part_vo = ("Part {n}: the thing about {t} that most people miss.")
        cta_vo = ("If you want a website or AI chatbot like this, "
                  "talk to Weblitex.")
    else:
        hook_vo = f"{topic} — aaj is ko seedha aur saaf samajhte hain."
        part_vo = ("Part {n}: {t} ke baare mein woh baat jo aksar miss "
                   "ho jati hai.")
        cta_vo = ("Agar aap ko aisi hi website ya AI chatbot chahiye to "
                  "Weblitex se rabta karein.")
    beats = [{"name": "Hook", "start": 0, "end": hook,
              "on_screen": f"{topic} — the one thing that matters",
              "vo": hook_vo}]
    t = hook
    labels = ["Problem / context", "The core idea", "How it works",
              "Proof / example"]
    for i in range(n_body):
        end = t + body_each if i < n_body - 1 else duration - cta
        beats.append({"name": labels[i], "start": t, "end": end,
                      "on_screen": f"{topic} — part {i + 1}",
                      "vo": part_vo.format(n=i + 1, t=topic)})
        t = end
    beats.append({"name": "CTA", "start": duration - cta, "end": duration,
                  "on_screen": "Weblitex — Umerkot",
                  "vo": cta_vo})
    for beat in beats:
        beat["vo_words"] = max(1, round((beat["end"] - beat["start"]) * WPM / 60))
    return beats


def _model_script(topic: str, duration: int, language: str,
                  session_memory) -> str | None:
    """Ask the model to write the VO script. None on any failure."""
    model = (session_memory or {}).get("model")
    if model is None:
        return None
    lang_note = ("Write in Roman Urdu (Latin script, not Urdu script)."
                 if language == "roman_urdu" else "Write in clear English.")
    try:
        text = model(
            f"Write a voiceover script for a {duration}-second video about "
            f"'{topic}'. {lang_note} Pace ~150 words per minute, so about "
            f"{max(1, round(duration * WPM / 60))} words total. Structure: "
            "a 3-second hook, then the content, then a call to action in "
            "the last 5 seconds. Write for the ear — short sentences, "
            "plain words, no invented facts, no prices, no superlatives "
            "like 'revolutionary'. Reply with the script only.")
    except Exception:
        return None
    return text.strip() or None


def build_plan(topic: str, duration: int, fmt: str, language: str,
               session_memory=None) -> str:
    aspect, res, platforms = _FORMATS[fmt]
    beats = _beats(topic, duration, language)
    total_words = sum(b["vo_words"] for b in beats)
    lines = [f"Video plan — {topic}",
             f"Length: {duration}s ({_fmt_time(duration)}), format: {fmt} "
             f"{aspect} {res} ({platforms}), voiceover: {language}, "
             f"~{total_words} words at {WPM} wpm.",
             "",
             "Beats:"]
    for beat in beats:
        lines.append(f"  {_fmt_time(beat['start'])}-{_fmt_time(beat['end'])} "
                     f"{beat['name']} (~{beat['vo_words']} words VO)")
        lines.append(f"    On screen: {beat['on_screen']}")
        lines.append(f"    VO: {beat['vo']}")
    lines += ["",
              "Edit notes (ECC workflow, our pipeline):",
              "- Structure before style — lock these beats before any visuals.",
              "- FFmpeg for deterministic cuts; Remotion for overlays, "
              "lower thirds and motion graphics.",
              "- Generate only what doesn't exist (VO, music, SFX) — the "
              "rest is real footage or real screens.",
              "- Final polish (pacing, captions, mix) is a human pass.",
              "",
              _PIPELINE_NOTE]
    return "\n".join(lines)


def build_script(topic: str, duration: int, language: str,
                 session_memory=None) -> str:
    beats = _beats(topic, duration, language)
    script = _model_script(topic, duration, language, session_memory)
    if script:
        header = (f"Voiceover script — {topic} ({duration}s, {language}, "
                  f"~{max(1, round(duration * WPM / 60))} words at {WPM} wpm, "
                  "written by the model)\n\n")
        return header + script + "\n\n" + _PIPELINE_NOTE
    lines = [f"Voiceover script — {topic} ({duration}s, {language}, "
             f"~{sum(b['vo_words'] for b in beats)} words at {WPM} wpm, "
             "template draft — the model was not available, so review "
             "and rewrite in your own words before recording)",
             ""]
    for beat in beats:
        lines.append(f"[{_fmt_time(beat['start'])}-{_fmt_time(beat['end'])}] "
                     f"{beat['name']}")
        lines.append(beat["vo"])
        lines.append("")
    lines.append(_PIPELINE_NOTE)
    return "\n".join(lines)


def reframe(platform: str) -> str:
    key = (platform or "").strip().lower()
    if key not in _PLATFORMS:
        return ("Kis platform ke liye reframe karoon? youtube, tiktok, "
                "instagram ya x bataiye.")
    aspect, res, cmd = _PLATFORMS[key]
    lines = [f"Reframe for {key}: {aspect}, {res}."]
    if cmd:
        lines.append(f"FFmpeg (centre crop): {cmd}")
    else:
        lines.append("No crop needed — export at this aspect from the "
                     "Remotion composition.")
    lines.append("Note: reframing crops the frame — check the subject "
                 "stays in frame; smart reframe is a manual review, not "
                 "automatic.")
    return "\n".join(lines)


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    if action == "reframe":
        return reframe(str((parameters or {}).get("platform") or ""))
    if action not in ("plan", "script"):
        return ("Video editing ke liye action bataiye: plan, script ya reframe.")
    topic = str((parameters or {}).get("topic") or "").strip()
    if not topic:
        return "Video kis topic par ho? Topic bataiye."
    duration = _parse_duration((parameters or {}).get("duration_seconds") or 60)
    fmt = str((parameters or {}).get("format") or "reel").strip().lower()
    if fmt not in _FORMATS:
        fmt = "reel"
    language = str((parameters or {}).get("language") or "roman_urdu").strip().lower()
    if language not in ("roman_urdu", "english"):
        language = "roman_urdu"
    if action == "plan":
        result = build_plan(topic, duration, fmt, language, session_memory)
    else:
        result = build_script(topic, duration, language, session_memory)
    if player:
        try:
            player.write_log(f"JARVIS: Video {action} ready — {topic}")
        except Exception:
            pass
    return result
