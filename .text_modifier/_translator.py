# Import Libraries
from translate import Translator
import re
import ctypes
import logging
import sys

# --- logging (fixes the undefined `log()` call later) ---
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__).warning


# import fasttext
# model = fasttext.load_model('lid.176.bin')
# def detect_language(text):
#     label, _ = model.predict(text)
#     return label[0].replace("__label__", "")


def _detect_languages():
    """
    Return (source_lang, target_lang) based on the *current* keyboard layout.
    Windows-only; falls back to Arabic on non-Windows or unknown layouts.
    """

    def get_current_keyboard_language():
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        thread_id = user32.GetWindowThreadProcessId(hwnd, 0)
        klid = user32.GetKeyboardLayout(thread_id)
        return klid & (2**16 - 1)  # LOWORD = LANGID

    # Guard: ctypes.windll only exists on Windows
    if sys.platform != "win32":
        return ("ar", "en")  # sensible default

    lang_id = get_current_keyboard_language()

    # Map LCID (LANGID) → ISO 639-1 codes
    mapping = {
        0x0409: "en",  # English (US)
        0x0809: "en",  # English (UK)
        0x0401: "ar",  # Arabic (Saudi Arabia)
        0x0C01: "ar",  # Arabic (Egypt)
        0x0407: "de",  # German  <-- FIXED: was "ge" (not a valid ISO code)
        0x040C: "fr",  # French
    }

    lang = mapping.get(lang_id, "ar")  # default Arabic

    # If current keyboard is Arabic → translate AR→EN; else EN→AR
    return ("en", "ar") if lang == "ar" else ("ar", "en")


def _split_text(text, max_len=400):
    """
    Split text into chunks ≤ max_len, breaking on sentence boundaries.
    A single over-long sentence is hard-split so we never exceed max_len.
    """
    # FIXED regex: removed duplicate `,` and use non-capturing grouping clearly
    sentences = re.split(r"(?<=[،؛؟,.;!?]) +|\n+", text)

    chunks, current, current_len = [], [], 0

    def flush():
        nonlocal current, current_len
        if current:
            chunks.append(" ".join(current).strip())
            current, current_len = [], 0

    for s in sentences:
        s = s.strip()
        if not s:
            continue

        # Hard-split sentences longer than max_len
        while len(s) > max_len:
            flush()
            chunks.append(s[:max_len])
            s = s[max_len:].lstrip()

        if current_len + len(s) > max_len:
            flush()

        current.append(s)
        current_len += len(s) + 1

    flush()
    return chunks


def translate(text):
    if not text or not text.strip():
        return text

    source_lang, target_lang = _detect_languages()

    # Nothing to do if source == target
    if source_lang == target_lang:
        return text

    translator = Translator(from_lang=source_lang, to_lang=target_lang)

    result_parts = []
    for chunk in _split_text(text):
        try:
            translated = translator.translate(chunk)
        except Exception as e:
            log(f"translate chunk failed: {e}")  # now `log` is defined
            translated = f"[translate error: {type(e).__name__}]"
        result_parts.append(translated)

    return " ".join(result_parts)


# print(translate("السلام عليكم ورحمة الله وبركاته أهلاً وسهلاً بكم"))

#####################
# Language Options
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
