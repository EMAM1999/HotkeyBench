# Import Libraries
from translate import Translator
import re

# import fasttext
## Load FastText Language Detection Model
# model = fasttext.load_model('lid.176.bin')
## Define Detection and Translation Functions
# def detect_language(text):
#     label, _ = model.predict(text)
#     return label[0].replace("__label__", "")

# def detect_language(text):
import ctypes


def _detect_languages():
    def get_current_keyboard_language():
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        thread_id = user32.GetWindowThreadProcessId(hwnd, 0)
        klid = user32.GetKeyboardLayout(thread_id)
        lid = klid & (2**16 - 1)
        return lid

    lang_id = get_current_keyboard_language()
    # Map LCID to ISO codes
    mapping = {
        0x0409: "en",  # English (US)
        0x0809: "en",  # English (UK)
        0x0401: "ar",  # Arabic (Saudi Arabia)
        0x0C01: "ar",  # Arabic (Egypt)
        
        0x0407: "ge",  # German
        0x040C: "fr",  # French
    }

    lang = mapping.get(lang_id, "ar")  # default Arabic

    return ("en", "ar") if lang == "ar" else (lang, "en")


def _split_text(text, max_len=400):
    """
    Split text into sentences/paragraphs under max_len.
    """
    # Split on sentence-ending punctuation or newlines
    sentences = re.split(r"(?<=[,،؟,;.!?]) +|\n+", text)

    chunks, current = [], []
    current_len = 0

    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if current_len + len(s) > max_len:
            chunks.append(" ".join(current))
            current, current_len = [s], len(s)
        else:
            current.append(s)
            current_len += len(s)

    if current:
        chunks.append(" ".join(current))

    return chunks


def translate(text):
    source_lang, target_lang = _detect_languages()
    translator = Translator(from_lang=source_lang, to_lang=target_lang)

    result_parts = []
    for chunk in _split_text(text):
        try:
            translated = translator.translate(chunk)
        except Exception as e:
            log(f"translate chunk failed: {e}")
            translated = f"[translate error: {type(e).__name__}]"
        result_parts.append(translated)

    return " ".join(result_parts)


# print(translate("Hello world"))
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
