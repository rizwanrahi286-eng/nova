"""Nova — automatic language detection.

Nova replies in the user's language, in voice AND in the chat board.
No manual language switch. Supported reply languages (per the approved
spec, 2026-12-04):

    en          English
    roman_urdu  Roman Urdu (Urdu written in Latin letters)
    sindhi      Sindhi (Arabic script — سنڌي)

Urdu script (اردو) is NOT offered as a reply language: per the 2026-12-04
decision the three languages are English, Roman Urdu and Sindhi only.
Arabic-script input that is technically Urdu is answered in Sindhi,
since Sindhi is the only Arabic-script language offered — that
judgement call is flagged in the plan, not hidden.

How detection works (stdlib, no model):
  * Arabic-script characters present → Sindhi (the only Arabic-script
    reply language). Sindhi-specific letters (ڀ, ٿ, ڃ, ڄ, ڌ, ڍ, ڳ, ڻ,
    ڱ, ۽, etc.) confirm it; plain Urdu-script text still maps to
    Sindhi per the rule above.
  * Otherwise, Roman Urdu is detected from a word list of common Roman
    Urdu words (main, hoon, kya, kar, sakta, aap, mera, hai, nahi, ...).
    A message with 2+ Roman Urdu marker words (or a majority of known
    words) counts as Roman Urdu.
  * Everything else → English.

detect() returns (language, confidence) where confidence is "high" when
the signal is unambiguous and "low" when it is a guess (mixed or very
short text). Callers use the stored user preference when confidence is
low, and remember the last detected language for the session.
"""

from __future__ import annotations

import re

# Sindhi-specific letters (Arabic script) — a strong Sindhi signal.
_SINDHI_LETTERS = set("ڀٿٽڄڃڇڍڌڏڙڍڱڻڳ۾ۿ")
# Any Arabic-script character (Urdu/Sindhi/Arabic ranges).
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

# Common Roman Urdu words — the detection vocabulary. Kept deliberately
# small and unambiguous: words that are rare in English text.
_ROMAN_URDU_WORDS = {
    "main", "mein", "hoon", "hun", "hai", "hain", "kya", "kaisa", "kaisi",
    "kar", "karo", "karna", "karni", "karoon", "karoonga", "sakta", "sakti",
    "sakte", "aap", "aapka", "aapki", "tum", "tumhara", "tumhari", "mera",
    "meri", "mere", "tera", "teri", "tere", "yeh", "ye", "woh", "wo",
    "nahi", "nahin", "na", "aur", "bhi", "ka", "ki", "ke", "ko", "se",
    "mein", "par", "tak", "liye", "batao", "bataiye", "bata", "dekho",
    "sunao", "karo", "chahiye", "chahte", "acha", "achha", "theek", "bohat",
    "bahut", "zaroor", "abhi", "kal", "aaj", "kab", "kahan", "kaise",
    "kyun", "kyon", "samajh", "samjho", "bolo", "bol", "likho", "parho",
    "kaam", "yaad", "rakho", "dhoondho", "subah", "shaam", "raat", "din",
    "salam", "assalam", "aoa", "shukriya", "meherbani", "janab", "sir",
    "mujhe", "mujh", "ham", "hum", "hamara", "hamari", "tumhe", "tumhein",
    "usko", "isko", "jis", "jo", "kuch", "koi", "sab", "sabhi", "ek",
    "teen", "pehla", "dusra", "bataein", "kardiya", "hogaya",
    "chal", "chalo", "ruko", "dekha", "suna", "samajh", "gaya", "aaya",
    "wala", "wali", "wale", "raha", "rahi", "rahe", "tha", "thi",
}

# A few common Sindhi words (Latin transliteration is NOT used — Sindhi
# replies are written in Arabic script; these Latin forms only help when
# a user writes Sindhi in Latin letters).
_SINDHI_LATIN_WORDS = {
    "maan", "aahiyan", "chha", "kayo", "kanda", "sindhi", "sindh",
    "muhinjo", "tuhinjo", "hik", "ba", "je", "te", "khe", "mein",
}

LANGUAGES = ("en", "roman_urdu", "sindhi")


def _words(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z]+", (text or "").lower())


def detect(text: str) -> tuple[str, str]:
    """Detect the language of `text`.

    Returns (language, confidence) with confidence "high" or "low".
    Empty text -> ("en", "low").
    """
    if not text or not text.strip():
        return "en", "low"
    if _ARABIC_RE.search(text):
        # Arabic script. Sindhi letters confirm Sindhi; otherwise the
        # standing rule still answers in Sindhi (only Arabic-script
        # language offered). Confidence is high only with Sindhi letters.
        if any(ch in _SINDHI_LETTERS for ch in text):
            return "sindhi", "high"
        return "sindhi", "low"
    words = _words(text)
    if not words:
        return "en", "low"
    ru = sum(1 for w in words if w in _ROMAN_URDU_WORDS)
    sd = sum(1 for w in words if w in _SINDHI_LATIN_WORDS)
    if sd and sd >= ru and sd >= 2:
        return "sindhi", "high"
    if ru >= 2 or (ru == 1 and len(words) <= 3):
        return "roman_urdu", "high" if ru >= 2 else "low"
    if ru == 1 and len(words) > 3:
        return "roman_urdu", "low"
    return "en", "high" if len(words) >= 2 else "low"


def greeting_for(language: str) -> str:
    """A short greeting in the reply language."""
    return {
        "roman_urdu": "Assalam-o-Alaikum!",
        "sindhi": "السلام عليڪم!",
        "en": "Hello!",
    }.get(language, "Hello!")


def not_understood(language: str) -> str:
    return {
        "roman_urdu": "Maaf kijiye, main samajh nahi saka — dobara bataiye?",
        "sindhi": "معاف ڪجو، مان سمجهي نه سگهيس — ٻيهر ٻڌايو؟",
        "en": "Sorry, I did not understand — could you say it again?",
    }.get(language, "Sorry, I did not understand — could you say it again?")
