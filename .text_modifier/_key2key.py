# Arabic <-> English map by location on the keyboard
arabic_to_english = {
    "ض": "q",
    "َ": "Q",
    "ص": "w",
    "ً": "W",
    "ث": "e",
    "ُ": "E",
    "ق": "r",
    "ٌ": "R",
    "ف": "t",
    "لإ": "T",
    "غ": "y",
    "إ": "Y",
    "ع": "u",
    "‘": "U",
    "ه": "i",
    "÷": "I",
    "خ": "o",
    "×": "O",
    "ح": "p",
    "؛": "P",
    "ج": "[",
    "<": "{",
    "د": "]",
    ">": "}",
    "ش": "a",
    "ِ": "A",
    "س": "s",
    "ٍ": "S",
    "ي": "d",
    # "]": "D",
    "ب": "f",
    # "[": "F",
    "ل": "g",
    "لأ": "G",
    "ا": "h",
    "أ": "H",
    "ت": "j",
    "ـ": "J",
    "ن": "k",
    "،": "K",
    "م": "l",
    "/": "L",
    "ك": ";",
    ":": ":",
    "ط": "'",
    # "\\": "]",
    # "|": "|",
    "ئ": "z",
    "~": "Z",
    "ء": "x",
    "ْ": "X",
    "ؤ": "c",
    "}": "C",
    "ر": "v",
    "{": "V",
    "لا": "b",
    "لآ": "B",
    "ى": "n",
    "آ": "N",
    "ة": "m",
    "’": "M",
    "و": ",",
    # ",": "<",
    "ز": ".",
    ".": ">",
    "ظ": "/",
    "؟": "?",
    "ذ": "`",
    "ّ": "~",
}

# English → Arabic alphabet map
english_to_arabic = {v: k for k, v in arabic_to_english.items()}


def auto_convert(text):
    def find(ch, dic):
        if dic == "en" and ch in english_to_arabic:
            return english_to_arabic[ch], "en"
        else:
            if ch in arabic_to_english:
                return arabic_to_english[ch], "ar"
            elif ch in english_to_arabic:
                return english_to_arabic[ch], "en"
        return ch, dic

    result = ""
    dic = "en"
    for i in range(0, len(text), 2):
        ch2 = text[i : i + 2]
        ch, dic = find(ch2, dic)
        if ch == ch2:
            for c in ch:
                re, dic = find(c, dic)
                result += re
        else:
            result += ch

    return result
