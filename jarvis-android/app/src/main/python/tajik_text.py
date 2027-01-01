"""Turns written text into plain Tajik letters that the voice can read."""

import re

UNITS = ("сифр як ду се чор панҷ шаш ҳафт ҳашт нуҳ даҳ ёздаҳ дувоздаҳ сездаҳ чордаҳ понздаҳ шонздаҳ ҳабдаҳ "
         "ҳаждаҳ нуздаҳ").split()
TENS = "бист сӣ чил панҷоҳ шаст ҳафтод ҳаштод навад".split()
HUNDREDS = "сад дусад сесад чорсад панҷсад шашсад ҳафтсад ҳаштсад нуҳсад".split()
SCALES = ((10 ** 9, "миллиард"), (10 ** 6, "миллион"), (1000, "ҳазор"))
LETTERS = set("оҷбкят уҳӯчеюцзмвпьфшгӣжэёйғаърсдилхқн")
SIGNS = {"%": " фоиз ", "°C": " дараҷа ", "°": " дараҷа ", "$": " доллар ", "€": " евро ", "₽": " рубл ", "№": " рақами ",
         "+": " ҷамъ ", "=": " баробар ба ", "×": " зарби ", "&": " ва "}
LATIN = (("sh", "ш"), ("ch", "ч"), ("zh", "ж"), ("kh", "х"), ("gh", "ғ"), ("th", "т"), ("ph", "ф"), ("oo", "у"), ("ee", "и"),
         ("ck", "к"), ("qu", "кв"), ("ya", "я"), ("yu", "ю"), ("yo", "ё"))
LATIN_ONE = dict(zip("abcdefghijklmnopqrstuvwxyz", ("а", "б", "к", "д", "е", "ф", "г", "ҳ", "и", "ҷ", "к", "л", "м", "н", "о", "п",
                                                     "қ", "р", "с", "т", "у", "в", "в", "кс", "й", "з")))
NAMES = {"youtube": "ютуб", "google": "гугл", "telegram": "телеграм", "instagram": "инстаграм", "whatsapp": "ватсап",
         "facebook": "фейсбук", "tiktok": "тикток", "wifi": "вайфай", "chrome": "хром", "android": "андроид", "sms": "эсэмэс",
         "ai": "эй ай", "km": "километр", "kg": "килограм"}
VOWELS = "аеёиоуӣӯэюя"


def number(n):
    """2026 -> ду ҳазору бисту шаш"""
    if n < 20:
        return UNITS[n]
    parts = []
    for size, name in SCALES:
        if n >= size:
            count, n = divmod(n, size)
            parts.append(name if size == 1000 and count == 1 else f"{number(count)} {name}")
    if n >= 100:
        parts.append(HUNDREDS[n // 100 - 1])
        n %= 100
    if n >= 20:
        parts.append(TENS[n // 10 - 2])
        n %= 10
    if n:
        parts.append(UNITS[n])
    return " ".join(p + ("ю" if p[-1] in VOWELS else "у") for p in parts[:-1]) + (" " if parts[1:] else "") + parts[-1]


def _digits(text):
    return number(int(text)) if len(text) <= 12 and (text == "0" or text[0] != "0") else " ".join(UNITS[int(d)] for d in text)


def _latin(match):
    word = match.group().lower()
    if word in NAMES:
        return NAMES[word]
    for a, b in LATIN:
        word = word.replace(a, b)
    return "".join(LATIN_ONE.get(c, c) for c in word)


def plain(text):
    """Display text without markdown, links and emoji left in the way of reading."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    return re.sub(r"[*_`#>|]+", " ", text)


def spoken(text):
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", text)  # 1 250 000
    text = re.sub(r"\+(\d{6,})", lambda m: " " + " ".join(UNITS[int(d)] for d in m[1]) + " ", text)  # phone number
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: _digits(str(int(m[1]))) + (" " + number(int(m[2])) if int(m[2]) else ""), text)
    text = re.sub(r"(?<![\w.,])[-−–](?=\d)", "минус ", text)
    for sign, word in SIGNS.items():
        text = text.replace(sign, word)
    text = re.sub(r"\b(\d+)[.,](\d{1,3})\b(?![.,]\d)", lambda m: f"{_digits(m[1])} вергул {_digits(m[2])}", text)
    text = re.sub(r"(\d+)-(?=[а-яёӣӯқғҳҷ])", lambda m: _digits(m[1]), text)  # 5-ум
    text = re.sub(r"\d+", lambda m: f" {_digits(m.group())} ", text)
    text = re.sub(r"[A-Za-z]+", _latin, text).lower()
    text = text.replace("ы", "и").replace("щ", "ш").replace("-", " ").replace("ї", "и")
    text = "".join(c if c in LETTERS else " " if not c.isalpha() else "" for c in text)
    return re.sub(r"\s+", " ", text).strip()


def parts(text, limit=160):
    """Sentences short enough to be spoken one by one, so that the voice starts quickly."""
    result = []
    for sentence in re.split(r"(?<=[.!?…;:])\s+|\n+", plain(text)):
        piece = ""
        for chunk in re.split(r"(?<=,)\s+", sentence):
            chunk = spoken(chunk)
            while len(chunk) > limit:
                cut = chunk.rfind(" ", 0, limit)
                cut = cut if cut > 0 else limit
                result.extend(filter(None, (piece, chunk[:cut])))
                piece, chunk = "", chunk[cut:].strip()
            if piece and len(piece) + len(chunk) > limit:
                result.append(piece)
                piece = ""
            piece = f"{piece} {chunk}".strip()
        if piece:
            result.append(piece)
    return result
