"""Script and function-word language identification for the supported alert languages."""

DEVANAGARI_MARATHI = ("आहे", "आहेत", "नाही", "करा", "तुमचा", "तुम्ही", "मला")
DEVANAGARI_HINDI = ("है", "हैं", "नहीं", "आप", "मैं", "करें", "रहा", "रही")


def identify_language(text):
    if not text or not str(text).strip():
        return {"language": "und", "method": "empty", "confidence": 0.0}
    counts = {
        "te": 0,
        "ta": 0,
        "kn": 0,
        "ml": 0,
        "bn": 0,
        "gu": 0,
        "pa": 0,
        "hi": 0,
    }
    ranges = {
        "te": (0x0C00, 0x0C7F),
        "ta": (0x0B80, 0x0BFF),
        "kn": (0x0C80, 0x0CFF),
        "ml": (0x0D00, 0x0D7F),
        "bn": (0x0980, 0x09FF),
        "gu": (0x0A80, 0x0AFF),
        "pa": (0x0A00, 0x0A7F),
        "hi": (0x0900, 0x097F),
    }
    letters = 0
    latin = 0
    for char in str(text):
        code = ord(char)
        if ("A" <= char <= "Z") or ("a" <= char <= "z"):
            latin += 1
            letters += 1
            continue
        for language, (start, end) in ranges.items():
            if start <= code <= end:
                counts[language] += 1
                letters += 1
                break
    if letters == 0:
        return {"language": "und", "method": "no_letters", "confidence": 0.0}
    best = max(counts, key=counts.get)
    if counts[best] > 0:
        if best == "hi":
            marathi_hits = sum(1 for word in DEVANAGARI_MARATHI if word in text)
            hindi_hits = sum(1 for word in DEVANAGARI_HINDI if word in text)
            if marathi_hits > hindi_hits:
                best = "mr"
        confidence = counts[best if best != "mr" else "hi"] / letters
        return {"language": best, "method": "unicode_script", "confidence": round(float(confidence), 4)}
    if latin > 0:
        return {"language": "en", "method": "latin_default", "confidence": round(latin / letters, 4)}
    return {"language": "und", "method": "unrecognized", "confidence": 0.0}
