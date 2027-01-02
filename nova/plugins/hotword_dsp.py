"""Nova DSP Hotword Engine (Day 27, 2027-01-02).

Research verified live 2027-01-02: openWakeWord (Apache-2.0) is the
mainstream on-device wake engine — 16 kHz audio in 80 ms frames
(1,280 samples), a 0-1 score per frame, custom phrase trained on
synthetic Piper speech with adversarial negatives (near-miss phrases
like bare "Nova" so talking *about* Nova stays quiet), target
<0.5 false activations/hour and <5% misses at a tuned threshold.
A public "Hey Nova" model exists (72.4% recall, Dec 2026 library)
but it is someone else's trained file behind sign-in — Nova does
not bundle or claim it.

Nova's own clean layer, built today:
  * A real detection core ready for the mic loop: feed it frame
    scores (from openWakeWord when installed + a model file is
    set) and it decides wake / no-wake with a tunable threshold
    (0.30-0.90), a 2-second refractory window (one "Hey Nova"
    never fires five times), and a consecutive-frame guard
    (a single spike frame is not a wake).
  * Model management: 'hotword model lagao <path.onnx>' validates
    the file (exists, .onnx/.tflite, sane size, no secret paths)
    and stores it; status reports engine + model honestly.
  * Privacy-first: OFF by default (opt-in), scores only — audio
    is never saved, logged or sent anywhere by this plugin.
  * 'hotword plan' — the exact training recipe for Muhammad's own
    "Hey Nova" model (synthetic positives, near-miss negatives,
    augmentation, threshold tuning) so the model step is ready.

Honest limit: until openWakeWord is installed on the laptop AND a
trained hey_nova model file is set, DSP listening is NOT active —
the transcript wake ('Hey Nova' on the live voice session, Day 4/18)
keeps working exactly as before. Status says this plainly; nothing
here pretends to hear what it cannot.
"""

from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime
from pathlib import Path

PLUGIN = {
    "name": "hotword_dsp",
    "description": (
        "Nova DSP Hotword Engine: on-device 'Hey Nova' detection "
        "core (openWakeWord-ready) — tunable threshold, 2s "
        "refractory, consecutive-frame guard, model file "
        "management, opt-in privacy (scores only, audio never "
        "saved). Actions: status | on | off | set_threshold | "
        "set_model | test_score | plan."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "status | on | off | set_threshold "
                               "| set_model | test_score | plan",
                "enum": ["status", "on", "off", "set_threshold",
                         "set_model", "test_score", "plan"],
            },
            "value": {"type": "STRING",
                      "description": "Threshold, model path, or "
                                     "score(s) depending on action"},
        },
        "required": ["action"],
    },
    "tier": "core",
    "brief": "DSP 'Hey Nova' hotword core — threshold, refractory, "
             "model ready, audio kabhi save nahi.",
}

FRAME_SAMPLES = 1280          # 80 ms at 16 kHz (openWakeWord frame)
SAMPLE_RATE = 16000
REFRACTORY_SECONDS = 2.0
CONSECUTIVE_FRAMES = 2        # spike guard: 2 frames >= threshold
MIN_THRESHOLD, MAX_THRESHOLD = 0.30, 0.90
MAX_MODEL_BYTES = 20 * 1024 * 1024
_SECRET_HINTS = (".env", "credential", "secret", ".key", ".pem",
                 "id_rsa", "password", "token")


def _paths(session_memory):
    paths = (session_memory or {}).get("paths")
    if paths is None:
        from ..paths import NovaPaths
        paths = NovaPaths()
    return paths


def _state_file(session_memory) -> Path:
    return _paths(session_memory).memory_dir / "hotword_dsp.json"


_DEFAULTS = {"enabled": False, "threshold": 0.5, "model_path": "",
             "detections": 0, "last_detection": "",
             "last_score": 0.0}


def load_state(session_memory=None) -> dict:
    state = dict(_DEFAULTS)
    try:
        raw = json.loads(
            _state_file(session_memory).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            state.update({k: raw[k] for k in _DEFAULTS if k in raw})
    except Exception:
        pass
    try:
        state["threshold"] = min(MAX_THRESHOLD, max(
            MIN_THRESHOLD, float(state["threshold"])))
    except Exception:
        state["threshold"] = 0.5
    return state


def _save(session_memory, state) -> None:
    path = _state_file(session_memory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def engine_available() -> bool:
    """True only if the openWakeWord runtime is really installed."""
    return importlib.util.find_spec("openwakeword") is not None


def model_ready(state: dict) -> bool:
    p = (state or {}).get("model_path") or ""
    return bool(p) and Path(p).is_file()


class HotwordDetector:
    """Pure detection core the mic loop feeds frame scores into.

    One wake = CONSECUTIVE_FRAMES frames at/above threshold, then
    a refractory window where further high scores are ignored.
    Disabled detector never fires. No audio is kept — scores only.
    """

    def __init__(self, threshold: float = 0.5, enabled: bool = True,
                 refractory: float = REFRACTORY_SECONDS,
                 consecutive: int = CONSECUTIVE_FRAMES):
        self.threshold = min(MAX_THRESHOLD, max(
            MIN_THRESHOLD, float(threshold)))
        self.enabled = bool(enabled)
        self.refractory = float(refractory)
        self.consecutive = max(1, int(consecutive))
        self._streak = 0
        self._last_fire = -1e18

    def feed(self, score: float, now: float | None = None) -> bool:
        """Feed one frame score; True exactly on the wake frame."""
        now = time.monotonic() if now is None else float(now)
        if not self.enabled:
            self._streak = 0
            return False
        try:
            score = float(score)
        except Exception:
            self._streak = 0
            return False
        if score < self.threshold:
            self._streak = 0
            return False
        self._streak += 1
        if self._streak < self.consecutive:
            return False
        if now - self._last_fire < self.refractory:
            return False
        self._last_fire = now
        self._streak = 0
        return True

    def feed_many(self, scores, start: float = 0.0,
                  frame_seconds: float = 0.08) -> int:
        """Count wakes in a score stream (tests / calibration)."""
        wakes = 0
        for i, score in enumerate(scores):
            if self.feed(score, now=start + i * frame_seconds):
                wakes += 1
        return wakes


def _status(session_memory) -> str:
    state = load_state(session_memory)
    engine = engine_available()
    model = model_ready(state)
    lines = [
        "🎙️ Nova DSP Hotword — 'Hey Nova' on-device detection core:",
        f"• DSP mode: {'ON' if state['enabled'] else 'OFF'} "
        f"(opt-in hai, 'hotword on' se chalu)",
        f"• Threshold: {state['threshold']:.2f} "
        f"({MIN_THRESHOLD:.2f}-{MAX_THRESHOLD:.2f}, "
        "'hotword threshold 0.6' se badlo)",
        f"• Guard: {CONSECUTIVE_FRAMES} lagataar frames + "
        f"{REFRACTORY_SECONDS:.0f}s refractory — aik 'Hey Nova' "
        "aik hi dafa jagata hai, spike par nahi",
        f"• Frame: {SAMPLE_RATE // 1000} kHz, 80 ms "
        f"({FRAME_SAMPLES} samples) — openWakeWord standard",
        "• Engine (openWakeWord): "
        + ("installed hai" if engine else
           "abhi installed nahi — laptop par 'pip install "
           "openwakeword' chahiye"),
        "• Model file: "
        + (state["model_path"] if model else
           "abhi set nahi — trained hey_nova.onnx "
           "'hotword model lagao <path>' se lagega"),
        f"• Detections ab tak: {state['detections']}"
        + (f" (aakhri {state['last_detection']})"
           if state["last_detection"] else ""),
        "• Privacy: sirf score dekha jata hai — audio kabhi save, "
        "log ya send nahi hota.",
    ]
    if engine and model and state["enabled"]:
        lines.append("✅ DSP listening tayyar hai.")
    else:
        lines.append(
            "ℹ️ Sach ye hai: DSP listening abhi active nahi "
            "(engine/model/opt-in baaki hai) — tab tak 'Hey Nova' "
            "live voice transcript se kaam karta rahega, jaise "
            "abhi karta hai. 'hotword plan' se apna model banane "
            "ka pura tareeqa dekho.")
    return "\n".join(lines)


def _plan() -> str:
    return (
        "🛠️ Apna 'Hey Nova' DSP model — pura plan (koi recording "
        "lazmi nahi):\n"
        "1. Positive clips: Piper TTS se 'Hey Nova' hazaron dafa, "
        "alag awazein/speed/pitch (synthetic — openWakeWord ke "
        "official models bhi 100% synthetic hain).\n"
        "2. Near-miss negatives: 'Nova', 'hey novel', 'hey noah' "
        "jaisi milti-julti awazein — taake Nova ke baare mein baat "
        "karne par galti se na jage.\n"
        "3. Augmentation: background noise/music + room reverb "
        "mila kar asal kamre jaisa mahaul.\n"
        "4. Train: sirf chhota classifier frozen speech embeddings "
        "par — CPU par bhi ho jata hai, GPU se tez.\n"
        "5. Threshold tune: target <0.5 galat jagna/hour, <5% miss "
        "— phir 'hotword model lagao hey_nova.onnx' + "
        "'hotword on'.\n"
        "Note: internet par kisi aur ka 'Hey Nova' model (72.4% "
        "recall) sign-in ke peeche hai — woh Nova mein bundle nahi "
        "kiya, apna trained model hi sahi rahega."
    )


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = (parameters or {}).get("action", "status")
    value = str((parameters or {}).get("value") or "").strip()
    state = load_state(session_memory)
    try:
        if action == "status":
            return _status(session_memory)
        if action == "plan":
            return _plan()
        if action in ("on", "off"):
            state["enabled"] = action == "on"
            _save(session_memory, state)
            if action == "off":
                return ("🎙️ DSP hotword OFF — mic score check band. "
                        "'Hey Nova' transcript wake waise hi "
                        "chalega.")
            ready = engine_available() and model_ready(state)
            return ("🎙️ DSP hotword ON (opt-in save ho gaya). "
                    + ("Engine + model tayyar — DSP listening "
                       "active." if ready else
                       "Lekin engine/model abhi baaki hai, is liye "
                       "DSP listening tab tak active nahi jab tak "
                       "woh na lagein — 'hotword status' dekho. "
                       "Transcript wake chalta rahega."))
        if action == "set_threshold":
            try:
                new = float(value)
            except ValueError:
                return ("Threshold number mein do, maslan "
                        "'hotword threshold 0.6'.")
            if not MIN_THRESHOLD <= new <= MAX_THRESHOLD:
                return (f"Threshold {MIN_THRESHOLD:.2f} se "
                        f"{MAX_THRESHOLD:.2f} ke darmiyan rakho — "
                        f"{new} is range se bahar hai, kuch change "
                        "nahi hua.")
            state["threshold"] = new
            _save(session_memory, state)
            return (f"🎙️ Hotword threshold {new:.2f} set ho gaya. "
                    "Zyada = kam galat jagna, kam = zyada asaan "
                    "jagna.")
        if action == "set_model":
            path = Path(value.strip("'\""))
            low = str(path).lower()
            if any(h in low for h in _SECRET_HINTS):
                return ("Ye path secret jaisa lagta hai — model "
                        "file wahan se nahi loon ga. .onnx/.tflite "
                        "model ka saaf path do.")
            if path.suffix.lower() not in (".onnx", ".tflite"):
                return ("Model file .onnx ya .tflite honi chahiye "
                        f"— '{path.name}' qabool nahi, kuch change "
                        "nahi hua.")
            if not path.is_file():
                return (f"Model file mili nahi: {path} — path "
                        "check karke dobara do, kuch change nahi "
                        "hua.")
            if path.stat().st_size > MAX_MODEL_BYTES:
                return ("Model file 20 MB se bari hai — wake model "
                        "chhota hota hai (aam tor par <1 MB), ye "
                        "file theek nahi lagti, kuch change nahi "
                        "hua.")
            state["model_path"] = str(path)
            _save(session_memory, state)
            return (f"🎙️ Hotword model set: {path.name} "
                    f"({path.stat().st_size // 1024} KB). "
                    + ("Engine bhi hai — 'hotword on' se DSP "
                       "listening chalu."
                       if engine_available() else
                       "Ab sirf engine baaki: laptop par "
                       "'pip install openwakeword', phir "
                       "'hotword on'."))
        if action == "test_score":
            scores = []
            for part in value.replace(",", " ").split():
                try:
                    scores.append(float(part))
                except ValueError:
                    return (f"Score number nahi samjha: '{part}' — "
                            "maslan 'hotword test 0.2 0.8 0.9'.")
            if not scores:
                return ("Test scores do, maslan "
                        "'hotword test 0.2 0.8 0.9'.")
            detector = HotwordDetector(
                threshold=state["threshold"], enabled=True)
            wakes = detector.feed_many(scores)
            state["last_score"] = scores[-1]
            if wakes:
                state["detections"] += wakes
                state["last_detection"] = datetime.now().strftime(
                    "%Y-%m-%d %H:%M")
            _save(session_memory, state)
            return (f"🎙️ Hotword test: scores {scores} par "
                    f"threshold {state['threshold']:.2f} se "
                    f"{wakes} wake"
                    + (" — 'Hey Nova' pehchana gaya. ✅" if wakes
                       else " — jagna nahi hua (guard/threshold).")
                    + " Ye sirf score test hai, asal mic nahi suna.")
    except Exception as exc:  # plugin contract: never raise
        return f"Hotword mein masla aaya: {exc}"
    return _status(session_memory)
