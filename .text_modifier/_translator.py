# _translator.py  —  complete, fixed
# - source language: detected from the text itself
# - target language: detected from the device (keyboard layout)
from translate import Translator
import re
import sys
import ctypes

# ---------- Source language: from the text ----------
_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")


def _detect_source_language(text: str) -> str:
    """Detect the language of the text itself."""
    if _ARABIC_RE.search(text):
        return "ar"
    return "en"


# ---------- Target language: from the device ----------
def _get_device_language() -> str:
    """Detect the device / system language from the active keyboard layout."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        thread_id = user32.GetWindowThreadProcessId(hwnd, 0)
        klid = user32.GetKeyboardLayout(thread_id)

        # LOWORD(klid) is the LANGID:
        #   low  10 bits = primary language
        #   next  4 bits = sublanguage
        lid = klid & 0xFFFF
        primary = lid & 0x3FF

        # Primary language IDs (from winnt.h, PRIMARYLANGID)
        primary_map = {
            0x01: "ar",  # Arabic  (all sublanguages: 0x0401, 0x0C01, 0x0801, …)
            0x09: "en",  # English (all sublanguages: 0x0409, 0x0809, 0x0C09, …)
            0x07: "de",  # German
            0x0C: "fr",  # French
            0x0A: "es",  # Spanish
            0x10: "it",  # Italian
            0x19: "ru",  # Russian
            0x11: "ja",  # Japanese
            0x04: "zh",  # Chinese (Simplified / Traditional)
        }
        return primary_map.get(primary, "en")
    except Exception:
        return "en"


# ---------- Chunking ----------
def _split_text(text, max_len=400):
    """Split text into sentences/paragraphs under max_len."""
    sentences = re.split(r"(?<=[,،؟,;.!?]) +|\n+", text)

    chunks, current = [], []
    current_len = 0

    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if current_len + len(s) > max_len:
            if current:
                chunks.append(" ".join(current))
            current, current_len = [s], len(s)
        else:
            current.append(s)
            current_len += len(s)

    if current:
        chunks.append(" ".join(current))

    return chunks


# ---------- Public API ----------
def translate(text: str) -> str:
    source_lang = _detect_source_language(text)  # from the text
    target_lang = _get_device_language()  # from the device

    if not text:
        return text

    if source_lang == target_lang:
        # Text is already in the device language — nothing to translate.
        return text

    translator = Translator(from_lang=source_lang, to_lang=target_lang)

    result_parts = []
    for chunk in _split_text(text):
        try:
            translated = translator.translate(chunk)
        except Exception as e:
            print(f"translate chunk failed: {e}", file=sys.stderr)
            translated = f"[translate error: {type(e).__name__}]"
        result_parts.append(translated)

    return " ".join(result_parts)


# Kept for reference / future UI use
language_options = {
    "English": "en",
    "Arabic": "ar",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
    "Italian": "it",
    "Russian": "ru",
    "Japanese": "ja",
    "Chinese (Simplified)": "zh",
}
