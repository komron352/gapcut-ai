"""OSONI МОНТАЖ "Neon Glass" edit style.

plan_beats()  decides what appears on screen and when (LLM, with a rule-based fallback).
sound_cues()  gives sound effects that match those beats.
render()      composites the graphics onto an already cut and graded video.

Only numpy and Pillow are required. With ai-edge-litert installed the big titles are
placed behind the speaker; without it they are drawn in front.
"""

import logging
import math
import re
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import transitions

logger = logging.getLogger("gapcut.neon")

ASSETS = Path(__file__).resolve().parent / "assets" / "neon"
FPS = 24
DEFAULT_ACCENT = "FF2A1F"
BEAT_TYPES = ("search", "hero", "punch", "stat", "pill", "window", "side", "cta")
# While these are on screen the word captions are hidden.
TEXT_BEATS = ("search", "hero", "punch", "stat", "cta")
MIN_LEN = {"search": 2.0, "hero": 1.1, "punch": 1.0, "stat": 1.3,
           "pill": 1.6, "window": 1.9, "side": 1.6, "cta": 2.2}
MAX_LEN = {"search": 4.5, "hero": 3.0, "punch": 2.6, "stat": 2.6,
           "pill": 4.0, "window": 4.0, "side": 3.5, "cta": 7.0}

ICON_WORDS = (
    ("phone", "телефон смартфон мобил айфон"),
    ("money", "пул даромад сомон доллар рубл деньг заработ доход фоида нарх цен маблағ"),
    ("sparkle", "зеҳни сунъ нейросет интеллект chatgpt промпт"),
    ("cap", "омӯз дарс курс донишҷӯ обуч урок учи таълим маҳорат навык"),
    ("edit", "монтаж capcut таҳрир эффект"),
    ("play", "видео ролик reels рилс тамошо клип youtube"),
    ("clock", "вақт соат дақиқ рӯз минут час время ҳафта моҳ день"),
    ("chat", "навис паём whatsapp telegram ватсап телеграм коммент пиш директ савол"),
    ("check", "тайёр иҷро осон метавон готов легко натиҷа результат"),
    ("search", "ҷустуҷӯ пайдо гугл google поиск найти"),
    ("user", "одам мизоҷ клиент люди муштар обуна подпис"),
)
ICONS = tuple(name for name, _ in ICON_WORDS) + ("star",)
CTA_WORDS = ("навис", "навиз", "фиристед", "фолов", "обуна", "занг", "whatsapp", "ватсап", "вотсап",
             "пишите", "напишите", "подпис", "звоните", "директ", "коммент", "ссылк",
             "суроға", "telegram", "телеграм")
NUMBER_WORDS = {"як", "ду", "се", "чор", "панҷ", "шаш", "ҳафт", "ҳашт", "нӯҳ", "даҳ",
                "бист", "сӣ", "чил", "панҷоҳ", "шаст", "ҳафтод", "ҳаштод", "навад", "сад",
                "ҳазор", "миллион", "десять", "двадцать", "тридцать", "сорок", "пятьдесят",
                "сто", "тысяч", "тысяча"}
UNIT_STEMS = ("дақиқ", "соат", "рӯз", "ҳафт", "моҳ", "сол", "сомон", "доллар", "рубл", "фоиз",
              "процент", "минут", "час", "ден", "дне", "недел", "месяц", "сония", "секунд",
              "нафар", "ҳазор", "миллион", "тысяч", "баробар", "раз")
SMALL_WORDS = {"ва", "ки", "дар", "ба", "бо", "аз", "то", "барои", "ин", "он", "ҳам", "ё",
               "и", "в", "на", "с", "к", "по", "за", "не", "а", "но", "что", "для", "это",
               "ман", "мо", "шумо", "я", "мы", "вы"}


# =========================================================
# PLANNING
# =========================================================

def _bare(text):
    return re.sub(r"[^\w%$+-]", "", str(text or ""), flags=re.UNICODE).strip("_")


def _join(words):
    return " ".join(w["word"].strip() for w in words).strip()


def _trim(text, limit=34):
    text = re.sub(r"\s+", " ", printable(text)).strip(" ,.;:—-")
    if len(text) <= limit:
        return text
    cut = text[:limit + 1].rsplit(" ", 1)[0]
    return (cut or text[:limit]).strip(" ,.;:—-")


@lru_cache(maxsize=512)
def _has_glyph(ch):
    """False when the font would draw the "missing glyph" box."""
    if ch.isspace():
        return True
    face = font(40, 600)
    box = face.getmask("\U0010FFFF")
    mask = face.getmask(ch)
    return mask.size != box.size or bytes(mask) != bytes(box)


def printable(text):
    return "".join(ch for ch in str(text or "") if _has_glyph(ch))


def pick_icon(text, used=()):
    low = str(text or "").lower()
    found = [name for name, stems in ICON_WORDS if any(s in low for s in stems.split())]
    for name in found:
        if name not in used:
            return name
    return found[0] if found else "star"


def split_groups(words, max_words=6, max_gap=0.45):
    """Inclusive (first, last) word ranges that follow pauses and punctuation."""
    # A number with its unit keeps its own group, together with two words before it.
    borders = set()
    i = 0
    while i < len(words):
        stat = _stat_range(words, i, min(len(words) - 1, i + 4))
        if not stat:
            i += 1
            continue
        lead = stat[0]
        while lead > max(0, stat[0] - 2) and words[lead]["start"] - words[lead - 1]["end"] < max_gap \
                and not words[lead - 1]["word"].rstrip().endswith((".", "!", "?", ",")):
            lead -= 1
        borders.update((lead, stat[1] + 1))
        i = stat[1] + 1

    groups, first = [], 0
    for i, word in enumerate(words):
        last = i + 1 == len(words)
        following = "" if last else _bare(words[i + 1]["word"]).lower()
        if not last and i + 1 not in borders:
            if following == "ки":
                continue  # "медонед, ки" stays together
            if i - first + 1 >= 3 and following in SMALL_WORDS:
                groups.append((first, i))
                first = i + 1
                continue
        gap = 0 if last else words[i + 1]["start"] - word["end"]
        ends = word["word"].rstrip().endswith((".", "!", "?", "…", ","))
        full = i - first + 1 >= max_words
        if full and not last and i - first + 1 == max_words and gap <= max_gap and not ends and \
                words[i + 1]["word"].rstrip().endswith((".", "!", "?", "…")):
            full = False  # do not leave the last word of a sentence for the next group
        if last or i + 1 in borders or full or gap > max_gap or (ends and i > first):
            groups.append((first, i))
            first = i + 1
    return groups


def _has_number(word):
    bare = _bare(word).lower()
    return bool(re.search(r"\d", bare)) or bare in NUMBER_WORDS


def _stat_range(words, a, b):
    """Number plus its unit ("30 дақиқа"); a lone number word is too ambiguous."""
    for i in range(a, b + 1):
        if not _has_number(words[i]["word"]):
            continue
        j = i
        while j < b and _has_number(words[j + 1]["word"]):
            j += 1
        unit = j < b and _bare(words[j + 1]["word"]).lower().startswith(UNIT_STEMS)
        raw = _join(words[i:j + 1])
        if unit:
            return i, j + 1
        if "%" in raw or "$" in raw:
            return i, j
    return None


def _key_range(words, a, b, limit=16):
    """One or two strong words, used as the big title."""
    def strength(i):
        bare = _bare(words[i]["word"]).lower()
        return -1 if bare in SMALL_WORDS else len(bare) + (4 if words[i].get("key") else 0)
    best = max(range(a, b + 1), key=strength)
    if best + 1 <= b and strength(best + 1) > 2 and len(_join(words[best:best + 2])) <= limit:
        return best, best + 1
    if best - 1 >= a and strength(best - 1) > 2 and len(_join(words[best - 1:best + 1])) <= limit:
        return best - 1, best
    return best, best


def find_contact(words):
    """Phone number that was spoken and transcribed as digits, if any."""
    match = re.search(r"\+?\d[\d\s()-]{7,18}\d", _join(words))
    if not match:
        return ""
    digits = re.sub(r"\D", "", match.group(0))
    return match.group(0).strip() if 9 <= len(digits) <= 15 else ""


def _first_cta(words):
    """Index of the first call-to-action word in the closing part of the video."""
    if not words:
        return None
    border = words[-1]["end"] * 0.6
    for i, word in enumerate(words):
        if word["start"] >= border and any(s in word["word"].lower() for s in CTA_WORDS):
            return i
    return None


def _cta_big(words):
    low = _join(words).lower()
    for stems, label in ((("whatsapp", "ватсап", "вотсап"), "WhatsApp"),
                         (("telegram", "телеграм"), "Telegram"),
                         (("директ",), "Direct")):
        if any(s in low for s in stems):
            return label
    return ""


def rule_beats(words, duration, closing=True):
    """Used when no LLM is configured or its answer is unusable."""
    groups = split_groups(words)
    beats, used = [], []
    last_stat = -99.0
    cycle = ("pill", "hero", "side", "", "pill", "punch", "window", "")
    step = 0
    cta_word = _first_cta(words) if closing else None
    for number, (a, b) in enumerate(groups):
        if cta_word is not None and b >= cta_word:
            # "Барои дохил шудан | ба курс WhatsApp": take the start of the sentence too.
            if number and groups[number - 1][0] > (beats[-1]["to"] if beats else -1) and \
                    not words[a - 1]["word"].rstrip().endswith((".", "!", "?")):
                a = groups[number - 1][0]
            beats.append({"type": "cta", "from": a, "to": len(words) - 1, "key": a})
            break
        text = _join(words[a:b + 1])
        if number == 0 and len(groups) > 2 and words[0]["start"] < 2.5:
            # A short opening line is merged with the next one: query, then answer.
            end = b if b - a >= 3 else groups[1][1]
            key = b + 1 if end != b else (a + b + 1) // 2
            beats.append({"type": "search", "from": a, "to": end, "key": key,
                          "icon": pick_icon(_join(words[key:end + 1]))})
            continue
        if beats and a <= beats[-1]["to"]:
            continue
        stat = _stat_range(words, a, b)
        if stat and words[a]["start"] - last_stat > 10:
            last_stat = words[a]["start"]
            beats.append({"type": "stat", "from": a, "to": stat[1], "key": stat[0]})
            continue
        kind = cycle[step % len(cycle)]
        step += 1
        if not kind:
            continue
        if kind in ("hero", "punch"):
            key, last = _key_range(words, a, b)
            beats.append({"type": kind, "from": a, "to": last, "key": key})
            continue
        icon = pick_icon(text, used[-2:])
        used.append(icon)
        if kind == "side":
            key, last = _key_range(words, a, b, 14)
            beats.append({"type": "side", "from": key, "to": b, "key": key,
                          "title": _join(words[key:last + 1]), "icon": icon})
        else:
            following = groups[number + 1] if number + 1 < len(groups) else None
            long = len(text) > 24
            head = _trim(text, 26)
            sub = text[len(head):] if long else ""
            if not sub and following and words[following[0]]["start"] - words[b]["end"] < 0.3:
                sub = _join(words[following[0]:following[1] + 1])
            beats.append({"type": kind, "from": a, "to": b, "key": a,
                          "title": head, "sub": _trim(sub, 32), "icon": icon})
    return beats


PROMPT = """You are a motion designer planning on-screen graphics for a talking-head Reel.
The transcript is given as numbered words with start times. The speech is Tajik and/or Russian.
Return JSON: {"beats":[{"type":..,"from":int,"key":int,"to":int,"title":str,"sub":str,"icon":str}]}
"from".."to" are inclusive word numbers during which the graphic is shown. Beats must be in order
and must not overlap. Leave some speech without graphics: about one beat per 2.5-4 seconds.
Types:
- search: only for the very first phrase. Words from..key-1 are typed into a search bar, key..to appear as the answer.
- hero: the strongest idea. Words from..key-1 small lead, key..to (1-2 words, max 16 letters) huge, behind the speaker's head.
- punch: same fields as hero, but on the chest. Alternate with hero.
- stat: a number with its unit (key..to) on a full-screen dark card, from..key-1 is the small lead. Only for real numbers.
- pill: small card with icon, title (max 26 letters) and optional sub (max 32 letters).
- window: bigger app-window card, same fields as pill. At most one or two.
- side: icon with one or two word label (title) beside the head. Good for lists: consecutive side beats.
- cta: only for the last beat, when the speaker asks viewers to write, call or subscribe.
  title = the one thing to write or press, max 14 letters (for example WhatsApp); sub = why, max 34 letters.
title and sub must use the speaker's language, correct spelling, and only what was said. No emojis.
icon is one of: %s."""


def clean_beats(raw, words, duration):
    """Validate, order and time the beats. Never trusts indexes or text from the LLM."""
    beats = []
    count = len(words)
    for item in raw if isinstance(raw, list) else []:
        try:
            kind = str(item["type"])
            a, b = int(item["from"]), int(item["to"])
            key = int(item.get("key", a) if item.get("key") is not None else a)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if kind not in BEAT_TYPES or not 0 <= a <= b < count:
            continue
        key = min(max(key, a), b)
        if kind == "search" and (beats or words[a]["start"] > 2.5 or key == a):
            continue
        if kind == "stat" and not any(_has_number(w["word"]) for w in words[key:b + 1]):
            kind = "punch"
        if beats and a <= beats[-1]["to"]:
            continue
        beat = {"type": kind, "from": a, "to": b, "key": key,
                "icon": item.get("icon") if item.get("icon") in ICONS else pick_icon(_join(words[a:b + 1]))}
        big = _join(words[key:b + 1]).strip(" ,.;:—-")
        if kind in ("hero", "punch", "stat"):
            if len(big) > 26:
                continue
            beat["lead"] = _trim(_join(words[a:key]), 34)
            beat["big"] = big.upper()
        elif kind == "search":
            beat["lead"] = _trim(_join(words[a:key]), 24)
            beat["big"] = _trim(big, 40)
        elif kind == "cta":
            part = words[a:]
            title = _trim(item.get("title"), 18) or _cta_big(part)
            sub = _trim(item.get("sub"), 38)
            if not title:
                k, last = _key_range(part, 0, len(part) - 1)
                title = _join(part[k:last + 1]).strip(" ,.!?")
            if not sub:
                low = title.lower().split()[0]
                stop = next((i for i, w in enumerate(part) if i and low in w["word"].lower()), len(part))
                sub = _trim(_join(part[:stop]), 38)
            beat.update(big=title, lead="" if sub.lower() == title.lower() else sub)
        else:
            beat["title"] = _trim(item.get("title"), 18 if kind == "side" else 30) or _trim(_join(words[a:b + 1]), 26)
            beat["sub"] = "" if kind == "side" else _trim(item.get("sub"), 34)
        beat["start"] = max(0.0, words[a]["start"] - 0.05)
        beat["key_at"] = max(beat["start"], words[key]["start"] - 0.05)
        beat["end"] = words[b]["end"] + 0.25
        beats.append(beat)
        if kind == "cta":
            break

    result = []
    for i, beat in enumerate(beats):
        kind = beat["type"]
        limit = beats[i + 1]["start"] if i + 1 < len(beats) else duration
        if kind == "cta":
            # The panel stays until the end of the video.
            beat["start"] = max(beat["start"], duration - MAX_LEN["cta"])
            beat["key_at"] = beat["start"]
            beat["end"] = duration + 1
        else:
            end = max(beat["end"], beat["start"] + MIN_LEN[kind], beat["key_at"] + 0.8)
            beat["end"] = min(end, beat["start"] + MAX_LEN[kind], limit)
        if beat["end"] - beat["start"] < 0.7 or beat["key_at"] > beat["end"] - 0.35:
            continue
        result.append(beat)

    # Two neighbouring "side" icons form a pair: the first waits for the second.
    side = None
    for i, beat in enumerate(result):
        if beat["type"] != "side":
            side = None
        elif side is not None and beat["start"] - side["start"] < 3.5:
            beat["slot"] = "right"
            side["end"] = beat["end"]
            side = None
        else:
            beat["slot"] = "left"
            side = beat
    return result


def fill_gaps(beats, words, duration, longest=4.0):
    """Graphics from the first second to the last: add simple ones where nothing is planned."""
    spare = clean_beats(rule_beats(words, duration, closing=False), words, duration)
    result = list(beats)
    for beat in spare:
        if beat["type"] in ("search", "cta", "side"):
            continue
        before = max([b["end"] for b in result if b["start"] <= beat["start"]], default=0.0)
        after = min([b["start"] for b in result if b["start"] > beat["start"]], default=duration)
        if after - before <= longest or beat["start"] < before + 0.8 or beat["end"] > after - 0.5:
            continue
        if beat["type"] == "stat" and any(b["type"] == "stat" and abs(b["start"] - beat["start"]) < 8 for b in result):
            continue
        result.append(beat)
    return sorted(result, key=lambda b: b["start"])


def _with_contact(beats, contact, duration):
    """The user entered a contact but no call to action was recognised: show it at the end."""
    start = duration - 2.8
    kept = []
    for beat in beats:
        end = min(beat["end"], start)
        if end - beat["start"] >= 0.9 and beat["key_at"] <= end - 0.5:
            kept.append(dict(beat, end=end))
    kept.append({"type": "cta", "from": 0, "to": 0, "key": 0, "icon": "chat", "start": start,
                 "key_at": start, "end": duration + 1, "lead": "Тамос бо мо", "big": _trim(contact, 28),
                 "contact": "", "plain": True})
    return kept


async def plan_beats(words, duration, ask_llm=None, contact=""):
    """ask_llm: async callable(system, user) -> dict or None."""
    words[:] = [w for w in (dict(w, word=printable(w["word"])) for w in words) if _bare(w["word"])]
    if not words:
        return []
    contact = printable(contact).strip()
    beats = []
    if ask_llm:
        listing = "\n".join(f"{i}\t{w['start']:.2f}\t{w['word']}" for i, w in enumerate(words))
        try:
            answer = await ask_llm(PROMPT % ", ".join(ICONS), listing)
            if isinstance(answer, dict):
                beats = clean_beats(answer.get("beats"), words, duration)
        except Exception:
            logger.warning("Neon plan: LLM answer was not usable", exc_info=True)
    source = "LLM"
    if len(beats) < max(2, duration / 12):
        source = "rules"
        beats = clean_beats(rule_beats(words, duration), words, duration)
    beats = fill_gaps(beats, words, duration)
    for beat in beats:
        if beat["type"] == "cta":
            beat["contact"] = _trim(contact, 28) or find_contact(words)
    if contact and duration >= 7 and not any(b["type"] == "cta" for b in beats):
        beats = _with_contact(beats, contact, duration)
    logger.info("Neon plan (%s): %s", source, ", ".join(b["type"] for b in beats))
    return beats


def sound_cues(beats):
    cues = []
    for beat in beats:
        start, kind = beat["start"], beat["type"]
        if kind == "search":
            cues += [(start, "pop", 0.7), (max(start, beat["key_at"] - 0.25), "click", 1.0),
                     (beat["key_at"], "whoosh", 0.8)]
        elif kind == "stat":
            cues += [(max(0.0, start - 0.1), "whoosh", 1.0), (beat["key_at"], "impact", 0.9),
                     (beat["end"] - 0.15, "whoosh", 0.9)]
        elif kind in ("hero", "punch"):
            cues.append((beat["key_at"], "hit" if kind == "punch" else "whoosh", 0.8))
        elif kind == "cta":
            cues += [(start, "whoosh", 1.0), (start + 0.45, "pop", 0.8)]
        else:
            cues.append((start, "pop", 0.8))
    return sorted(cues)


# =========================================================
# DRAWING HELPERS
# =========================================================

def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def overshoot(x):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + 2.2 * x ** 3 + 1.2 * x ** 2


@lru_cache(maxsize=64)
def font(size, weight=600):
    face = ImageFont.truetype(str(ASSETS / "Inter.ttf"), max(8, int(size)))
    # Axis order in the file: optical size, weight.
    face.set_variation_by_axes([min(32, max(14, int(size))), weight])
    return face


def text_width(text, size, weight=600, spacing=0.0):
    return font(size, weight).getlength(text) + spacing * max(0, len(text) - 1)


def wrap_fit(text, size, weight, max_width, max_lines=1, minimum=0.55, spacing=0.0):
    """Largest size (down to size*minimum) at which the text fits; returns (size, lines)."""
    for factor in (1.0, 0.92, 0.84, 0.76, 0.68, 0.6, minimum):
        current = max(10, int(size * factor))
        lines = [""]
        for token in text.split():
            trial = (lines[-1] + " " + token).strip()
            if lines[-1] and text_width(trial, current, weight, spacing) > max_width:
                lines.append(token)
            else:
                lines[-1] = trial
        if len(lines) <= max_lines and all(
            text_width(line, current, weight, spacing) <= max_width for line in lines
        ):
            return current, lines
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    widest = max(text_width(line, current, weight, spacing) for line in lines)
    return max(8, int(current * min(1.0, max_width / max(widest, 1)))), lines


class Sprite:
    """RGB colour plus float alpha; origin is the centre of the text or icon."""

    def __init__(self, image):
        data = np.asarray(image)
        self.rgb = data[..., :3].astype(np.float32)
        self.a = data[..., 3].astype(np.float32) / 255.0
        self.h, self.w = self.a.shape

    def scaled(self, factor):
        if abs(factor - 1) < 0.01:
            return self
        size = (max(1, int(self.w * factor)), max(1, int(self.h * factor)))
        image = Image.fromarray(np.dstack([self.rgb, self.a * 255]).astype(np.uint8), "RGBA")
        return Sprite(image.resize(size, Image.BILINEAR))


def text_mask(lines, size, weight, spacing=0.0, align="center", leading=1.14, pad=0):
    face = font(size, weight)
    widths = [text_width(line, size, weight, spacing) for line in lines]
    width, step = int(max(widths)) + 2, int(size * leading)
    mask = Image.new("L", (width + pad * 2, step * len(lines) + pad * 2), 0)
    draw = ImageDraw.Draw(mask)
    for i, line in enumerate(lines):
        x = pad + (0 if align == "left" else (width - widths[i]) / 2)
        # "lm" anchors at half the em height, which keeps lines steady for Ғ, Ӣ and Ҷ.
        y = pad + step * i + step / 2
        if spacing:
            for ch in line:
                draw.text((x, y), ch, fill=255, font=face, anchor="lm")
                x += face.getlength(ch) + spacing
        else:
            draw.text((x, y), line, fill=255, font=face, anchor="lm")
    return mask


@lru_cache(maxsize=32)
def text_sprite(lines, size, weight=600, color=(255, 255, 255), shadow=0.55,
                glow=None, spacing=0.0, align="center"):
    """Text with either a soft dark shadow or a coloured glow."""
    pad = int(size * (0.8 if glow else 0.4)) + 2
    mask = text_mask(lines, size, weight, spacing, align, pad=pad)
    if glow:
        near = np.asarray(mask.filter(ImageFilter.GaussianBlur(size * 0.10)), np.float32) / 255
        far = np.asarray(mask.filter(ImageFilter.GaussianBlur(size * 0.28)), np.float32) / 255
        back, back_color = np.clip(near * 0.7 + far * 0.9, 0, 1), glow
    else:
        soft = mask.filter(ImageFilter.GaussianBlur(max(1, size * 0.11)))
        back, back_color = np.asarray(soft, np.float32) / 255 * shadow, (0, 0, 0)
    front = np.asarray(mask, np.float32) / 255
    alpha = front + back * (1 - front)
    rgb = (np.asarray(color, np.float32) * front[..., None]
           + np.asarray(back_color, np.float32) * (back * (1 - front))[..., None])
    rgb /= np.maximum(alpha, 1e-3)[..., None]
    data = np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)
    return Sprite(Image.fromarray(data, "RGBA"))


@lru_cache(maxsize=64)
def icon_sprite(name, size, tile=True):
    """White line icon, optionally on a dark rounded tile. Drawn 4x larger, then reduced."""
    k = 4
    s = int(size) * k
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    white = (255, 255, 255, 255)
    if tile:
        draw.rounded_rectangle((1, 1, s - 2, s - 2), s * 0.23, fill=(38, 38, 44, 245),
                               outline=(96, 96, 104, 255), width=max(2, s // 60))
    lo, span = (0.24, 0.52) if tile else (0.06, 0.88)
    line = max(2, int(s * span * 0.10))

    def p(x, y):
        return s * (lo + span * x), s * (lo + span * y)

    def box(x0, y0, x1, y1):
        return (*p(x0, y0), *p(x1, y1))

    if name == "play":
        draw.polygon([p(.2, .08), p(.95, .5), p(.2, .92)], fill=white)
    elif name == "check":
        draw.line([p(.05, .55), p(.38, .86), p(.96, .16)], fill=white, width=int(line * 1.4), joint="curve")
    elif name == "phone":
        draw.rounded_rectangle(box(.22, 0, .78, 1), s * span * .12, outline=white, width=line)
        draw.line([p(.42, .1), p(.58, .1)], fill=white, width=line)
    elif name == "sparkle":
        for cx, cy, r in ((.42, .56, .44), (.86, .14, .16)):
            points = []
            for i in range(8):
                radius = r if i % 2 == 0 else r * .26
                angle = math.pi / 4 * i
                points.append(p(cx + radius * math.sin(angle), cy - radius * math.cos(angle)))
            draw.polygon(points, fill=white)
    elif name == "cap":
        draw.polygon([p(.5, .12), p(1, .4), p(.5, .68), p(0, .4)], fill=white)
        draw.polygon([p(.22, .58), p(.5, .74), p(.78, .58), p(.78, .78), p(.5, .92), p(.22, .78)], fill=white)
    elif name == "edit":
        for x0, x1, y in ((.0, .55, .18), (.3, 1, .5), (.1, .7, .82)):
            draw.rounded_rectangle(box(x0, y - .1, x1, y + .1), s * span * .08, fill=white)
    elif name == "clock":
        draw.ellipse(box(.02, .02, .98, .98), outline=white, width=line)
        draw.line([p(.5, .22), p(.5, .52), p(.72, .64)], fill=white, width=line, joint="curve")
    elif name == "chat":
        draw.rounded_rectangle(box(0, .08, 1, .78), s * span * .2, outline=white, width=line)
        draw.polygon([p(.2, .74), p(.2, 1), p(.48, .74)], fill=white)
        for x in (.28, .5, .72):
            draw.ellipse(box(x - .06, .37, x + .06, .49), fill=white)
    elif name == "search":
        draw.ellipse(box(.02, .02, .72, .72), outline=white, width=line)
        draw.line([p(.64, .64), p(.97, .97)], fill=white, width=line)
    elif name == "user":
        draw.ellipse(box(.28, .02, .72, .46), fill=white)
        draw.pieslice(box(.06, .56, .94, 1.44), 180, 360, fill=white)
    elif name == "money":
        draw.ellipse(box(.0, .0, 1, 1), outline=white, width=line)
        draw.text(p(.5, .5), "$", fill=white, font=font(s * span * .7, 700), anchor="mm")
    elif name == "hand":
        draw.rounded_rectangle(box(.34, .0, .54, .7), s * span * .1, fill=white)
        draw.rounded_rectangle(box(.34, .36, .96, .98), s * span * .2, fill=white)
        draw.line([p(.14, .5), p(.42, .8)], fill=white, width=line * 2)
    else:  # star
        points = []
        for i in range(10):
            radius = .52 if i % 2 == 0 else .22
            angle = math.pi / 5 * i
            points.append(p(.5 + radius * math.sin(angle), .53 - radius * math.cos(angle)))
        draw.polygon(points, fill=white)
    return Sprite(image.resize((int(size), int(size)), Image.LANCZOS))


def blit(frame, sprite, cx, cy, opacity=1.0, scale=1.0, weight=None, keep=None):
    """Alpha-blend a sprite centred at (cx, cy).

    weight: per-column multiplier. keep: full-frame mask of visible background.
    """
    if opacity <= 0.01:
        return
    if scale != 1.0:
        sprite = sprite.scaled(scale)
    height, width = frame.shape[:2]
    x0, y0 = int(round(cx - sprite.w / 2)), int(round(cy - sprite.h / 2))
    left, top = max(0, x0), max(0, y0)
    right, bottom = min(width, x0 + sprite.w), min(height, y0 + sprite.h)
    if right <= left or bottom <= top:
        return
    sx, sy = slice(left - x0, right - x0), slice(top - y0, bottom - y0)
    alpha = sprite.a[sy, sx] * opacity
    if weight is not None:
        alpha = alpha * weight[None, sx]
    if keep is not None:
        alpha = alpha * keep[top:bottom, left:right]
    area = frame[top:bottom, left:right]
    mixed = area + (sprite.rgb[sy, sx] - area) * alpha[..., None]
    frame[top:bottom, left:right] = mixed.astype(np.uint8)


@lru_cache(maxsize=4)
def panel_masks(w, h, radius, glow, line):
    """Fill, border and outer glow of a rounded rectangle, with a margin for the glow."""
    margin = glow * 3
    y, x = np.mgrid[0:h + margin * 2, 0:w + margin * 2].astype(np.float32)
    dx = np.abs(x - margin - (w - 1) / 2) - (w / 2 - radius)
    dy = np.abs(y - margin - (h - 1) / 2) - (h / 2 - radius)
    dist = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - radius
    fill = np.clip(0.5 - dist, 0, 1)
    border = np.clip(line / 2 + 0.5 - np.abs(dist + line / 2), 0, 1)
    halo = np.exp(-np.abs(dist) / glow) * np.where(dist > 0, 0.62, 0.30)
    return fill, border, halo, margin


def panel(frame, cx, cy, w, h, radius, accent, u, opacity=1.0, dark=0.55, glow=1.0):
    """Frosted dark glass with a glowing accent border."""
    w, h = max(4, int(w)), max(4, int(h))
    radius = int(min(radius, w / 2, h / 2))
    fill, border, halo, margin = panel_masks(w, h, radius, max(4, int(13 * u)), max(1.5, 2.4 * u))
    height, width = frame.shape[:2]
    x0, y0 = int(round(cx - w / 2)) - margin, int(round(cy - h / 2)) - margin
    left, top = max(0, x0), max(0, y0)
    right, bottom = min(width, x0 + fill.shape[1]), min(height, y0 + fill.shape[0])
    if right <= left or bottom <= top or opacity <= 0.01:
        return
    part = (slice(top - y0, bottom - y0), slice(left - x0, right - x0))
    area = frame[top:bottom, left:right]
    # Blur at 1/8 size: as smooth as a real blur and many times cheaper.
    image = Image.fromarray(area)
    small = image.resize((max(2, image.width // 8), max(2, image.height // 8)), Image.BILINEAR)
    blurred = np.asarray(
        small.filter(ImageFilter.GaussianBlur(2)).resize(image.size, Image.BICUBIC), np.float32)
    glass = blurred * (1 - dark) + np.float32((17, 17, 20)) * dark
    out = area.astype(np.float32)
    f = (fill[part] * opacity)[..., None]
    out += (glass - out) * f
    light = np.clip(halo[part] * glow, 0, 1)[..., None] * opacity
    color = np.asarray(accent, np.float32)
    out += (color - out) * light * 0.75
    out += (color - out) * (border[part] * opacity)[..., None]
    frame[top:bottom, left:right] = np.clip(out, 0, 255).astype(np.uint8)


def motion_blur(frame, strength):
    """Horizontal smear for whip transitions."""
    height, width = frame.shape[:2]
    narrow = max(4, int(width / (1 + strength * 50)))
    image = Image.fromarray(frame).resize((narrow, height), Image.BOX)
    return np.asarray(image.resize((width, height), Image.BILINEAR)).copy()


# =========================================================
# SPEAKER: mask and head position
# =========================================================

class Speaker:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.net = None
        self.top, self.center, self.head = 0.30 * height, width / 2, 0.28 * width
        self.known = False
        self.previous = None
        try:
            from ai_edge_litert.interpreter import Interpreter
            self.net = Interpreter(str(ASSETS / "selfie_segmenter.tflite"), num_threads=1)
            self.net.allocate_tensors()
            self.inp = self.net.get_input_details()[0]["index"]
            self.out = self.net.get_output_details()[0]["index"]
        except Exception:
            self.net = None
            logger.warning("Speaker mask is off: ai-edge-litert is not available")

    def _raw(self, frame):
        small = Image.fromarray(frame).resize((256, 256), Image.BILINEAR)
        self.net.set_tensor(self.inp, np.asarray(small, np.float32)[None] / 255.0)
        self.net.invoke()
        return self.net.get_tensor(self.out)[0, ..., 0]

    def background(self, frame, first):
        """1 where the background is visible, 0 where the speaker is."""
        if self.net is None:
            return None
        mask = self._raw(frame)
        if not first and self.previous is not None:
            mask = mask * 0.7 + self.previous * 0.3
        self.previous = mask
        sharp = np.clip((mask - 0.35) / 0.4, 0, 1)
        image = Image.fromarray((sharp * 255).astype(np.uint8)).resize((self.w, self.h), Image.BICUBIC)
        return 1 - np.asarray(image, np.float32) / 255

    def locate(self, frame):
        """Update head position; keeps the last known one when nobody is visible."""
        if self.net is None:
            return
        mask = self._raw(frame) > 0.5
        rows = mask.sum(axis=1)
        solid = np.flatnonzero(rows >= 10)
        if mask.mean() < 0.04 or not len(solid):
            self.known = False
            return
        top = int(solid[0])
        # Go down to ear level: the row whose depth is about half the head width there.
        row = min(255, top + 8)
        while row < 255 and (row - top) * self.h < 0.55 * rows[row] * self.w:
            row += 1
        band = mask[max(top, row - 3):row + 1]
        widths = band.sum(axis=1)
        if widths.max() == 0:
            return
        columns = np.flatnonzero(band.any(axis=0))
        self.top = top / 256 * self.h
        self.head = float(np.median(widths)) / 256 * self.w
        self.center = float(columns.mean()) / 256 * self.w
        self.known = True


# =========================================================
# COMPOSITOR
# =========================================================

class Neon:
    def __init__(self, width, height, words, beats, accent, captions=True, text_scale=1.0):
        self.w, self.h = width, height
        self.u = min(width, height * 9 / 16) / 720.0
        if width > height:
            self.u = height / 900.0
        self.accent = tuple(int(accent[i:i + 2], 16) for i in (0, 2, 4))
        self.hot = tuple(int(c + (255 - c) * 0.62) for c in self.accent)
        self.words, self.beats = words, beats
        self.text_scale = text_scale
        self.speaker = Speaker(width, height)
        self.groups = self._caption_groups() if captions else []
        self.layout = {}

    # --- layout ---------------------------------------------------------

    def _chest(self):
        s = self.speaker
        return min(max(s.top + s.head * 1.25 + 0.09 * self.h, 0.50 * self.h), 0.77 * self.h)

    def place(self, key, frame):
        """Positions are measured once per element, so graphics never jitter."""
        if key not in self.layout:
            self.speaker.locate(frame)
            s, h = self.speaker, self.h
            room = s.top / h
            self.layout[key] = {
                "chest": self._chest(),
                # Too little air above the head: cards go to the lower third instead.
                "card_room": room,
                "behind": room > 0.17 and s.head < 0.5 * self.w and s.net is not None and s.known,
                "top": s.top, "head": s.head, "center": s.center,
            }
        return self.layout[key]

    def _caption_groups(self):
        """One word at a time; short words stick to the next one."""
        blocked = [(b["start"], b["end"]) for b in self.beats if b["type"] in TEXT_BEATS]
        groups, current = [], []
        for i, word in enumerate(self.words):
            current.append(word)
            bare = _bare(word["word"])
            following = self.words[i + 1] if i + 1 < len(self.words) else None
            if following and following["start"] - word["end"] < 0.25 and len(current) < 2 and (
                len(bare) <= 3 or word["end"] - word["start"] < 0.14
            ):
                continue
            groups.append(current)
            current = []
        result = []
        for i, group in enumerate(groups):
            start = group[0]["start"]
            end = group[-1]["end"] + 0.25
            if i + 1 < len(groups):
                end = min(end, groups[i + 1][0]["start"])
            end = max(end, start + 0.12)
            if any(a - 0.02 <= (start + end) / 2 < b for a, b in blocked):
                continue
            for a, b in blocked:
                if start < a < end:
                    end = a
                elif start < b < end:
                    start = b
            text = _join(group).strip(" .;:—-")
            if text and end - start > 0.05:
                result.append({"start": start, "end": end, "text": text})
        return result

    # --- shared pieces --------------------------------------------------

    def sweep_title(self, frame, lines, size, cx, cy, t, opacity=1.0, scale=1.0,
                    keep=None, spacing=0.0, reveal=True, period=1.6):
        """White title; an accent-coloured light runs through the letters."""
        white = text_sprite(tuple(lines), size, 700, spacing=spacing, shadow=0.5)
        red = text_sprite(tuple(lines), size, 700, color=self.accent, glow=self.accent, spacing=spacing)
        axis = np.linspace(0, 1, white.w, dtype=np.float32)
        show = np.clip((ease(t / 0.35) * 1.25 - axis) / 0.25, 0, 1) if reveal else np.ones_like(axis)
        place = -0.15 + 1.3 * ((t % period) / (period * 0.6))
        light = np.exp(-((axis - place) / 0.11) ** 2)
        red_axis = np.linspace(0, 1, red.w, dtype=np.float32)
        # The glow sprite is wider; remap its columns to the letters of the white one.
        letters = np.clip((red_axis - 0.5) * red.w / white.w + 0.5, 0, 1)
        red_weight = np.interp(letters, axis, light * show)
        if scale != 1.0:
            white, red = white.scaled(scale), red.scaled(scale)
            show = np.interp(np.linspace(0, 1, white.w), axis, show)
            light = np.interp(np.linspace(0, 1, white.w), axis, light)
            red_weight = np.interp(np.linspace(0, 1, red.w), red_axis, red_weight)
        show, light = show.astype(np.float32), light.astype(np.float32)
        blit(frame, white, cx, cy, opacity, weight=show * (1 - 0.75 * light), keep=keep)
        blit(frame, red, cx, cy, opacity, weight=red_weight.astype(np.float32), keep=keep)

    @staticmethod
    def in_out(beat, t, fade_in=0.28, fade_out=0.2):
        local = t - beat["start"]
        left = beat["end"] - t
        return ease(local / fade_in) * min(1.0, max(0.0, left / fade_out)), local, left

    # --- beats ----------------------------------------------------------

    def draw_caption(self, frame, t):
        for i, group in enumerate(self.groups):
            if group["start"] <= t < group["end"]:
                spot = self.place(("caption", int(group["start"] / 1.5)), frame)
                p = ease((t - group["start"]) / 0.16)
                size, lines = wrap_fit(group["text"], 42 * self.u * self.text_scale, 600, self.w * 0.8)
                blit(frame, text_sprite(tuple(lines), size, 600, shadow=0.75),
                     self.w / 2, spot["chest"] + (1 - p) * 10 * self.u, 0.25 + 0.75 * p)
                return

    def draw_title(self, frame, beat, t, spot, clean):
        u = self.u
        opacity, _, left = self.in_out(beat, t, 0.2, 0.16)
        behind = beat["type"] == "hero" and spot["behind"]
        size, lines = wrap_fit(beat["big"], 84 * u * self.text_scale, 700, self.w * 0.88,
                               1 if behind else 2)
        block = size * 1.14 * len(lines)
        keep = None
        if behind:
            keep = self.speaker.background(clean, beat.get("fresh", True))
            beat["fresh"] = False
            cy = spot["top"] + 0.012 * self.h
        else:
            cy = spot["chest"] + block * 0.30
        cy -= (1 - min(1, left / 0.16)) * 14 * u
        if beat["lead"]:
            lead_size, lead = wrap_fit(beat["lead"], 32 * u * self.text_scale, 600, self.w * 0.8)
            blit(frame, text_sprite(tuple(lead), lead_size, 600, shadow=0.75),
                 self.w / 2, cy - block / 2 - 20 * u, opacity, keep=keep)
        local = t - beat["key_at"]
        if local >= 0:
            self.sweep_title(frame, lines, size, self.w / 2, cy, local, opacity, keep=keep,
                             scale=0.9 + 0.1 * overshoot(local / 0.3))

    def draw_stat(self, frame, beat, t):
        """Full-screen dark card entered and left with a whip."""
        whip = 0.22
        enter, leave = (t - beat["start"]) / whip, (beat["end"] - t) / whip
        card = np.empty_like(frame)
        card[:] = (25, 25, 28)
        u, cx, cy = self.u, self.w / 2, self.h * 0.5
        spacing = 4 * u
        if beat["lead"]:
            lead_size, lead = wrap_fit(beat["lead"], 27 * u, 500, self.w * 0.7, spacing=spacing)
            blit(card, text_sprite(tuple(lead), lead_size, 500, color=(214, 214, 218), spacing=spacing),
                 cx, cy - 76 * u, ease((t - beat["start"]) / 0.4))
        local = t - beat["key_at"]
        if local >= 0:
            size, lines = wrap_fit(beat["big"], 82 * u, 700, self.w * 0.84, 2, spacing=spacing)
            hot = text_sprite(tuple(lines), size, 700, color=self.hot, glow=self.accent, spacing=spacing)
            cold = text_sprite(tuple(lines), size, 700, spacing=spacing)
            heat = 1 - ease((local - 0.35) / 0.6)
            scale = 1.25 - 0.25 * ease(local / 0.25)
            show = ease(local / 0.18)
            blit(card, hot, cx, cy, show * (0.35 + 0.65 * heat), scale)
            blit(card, cold, cx, cy, show * (1 - heat), scale)
        if enter >= 1 and leave >= 1:
            return card
        if enter < 1:
            progress, old, new = ease(enter), frame, card
        else:
            progress, old, new = 1 - ease(leave), card, frame
        shift = int(self.w * min(1.0, max(0.0, progress)))
        joined = np.concatenate([old[:, shift:], new[:, :shift]], axis=1)
        return motion_blur(joined, math.sin(math.pi * progress))

    def draw_card(self, frame, beat, t, spot):
        """Pill or window card above the head."""
        u = self.u
        opacity, local, left = self.in_out(beat, t, 0.22, 0.18)
        scale = (0.72 + 0.28 * overshoot(local / 0.34)) * (0.75 + 0.25 * min(1, left / 0.18))
        window = beat["type"] == "window"
        title_size, title = wrap_fit(beat["title"], (31 if window else 30) * u, 600, 420 * u)
        title_w = text_width(title[0], title_size, 600)
        sub_size, sub, sub_w = 0, None, 0
        if beat["sub"]:
            sub_size, sub = wrap_fit(beat["sub"], 21 * u, 400, 420 * u)
            sub_w = text_width(sub[0], sub_size, 400)
        text_w = max(title_w, sub_w)
        if window:
            w, h = max(360 * u, text_w + 70 * u), (225 if sub else 205) * u
        else:
            w, h = text_w + 120 * u, 88 * u
        room = spot["card_room"] * self.h
        if room > h + 0.07 * self.h:
            cy = max(0.055 * self.h + h / 2, room - h / 2 - 0.045 * self.h)
        else:
            cy = min(spot["chest"] + 0.05 * self.h + h / 2, 0.97 * self.h - h / 2)
        cx = self.w / 2
        pulse = 0.85 + 0.25 * math.sin(local * 3.2)
        panel(frame, cx, cy, w * scale, h * scale, 24 * u * scale, self.accent, u, opacity, 0.84, pulse)

        def put(sprite, x, y, alpha=1.0):
            blit(frame, sprite, cx + x * scale, cy + y * scale, opacity * alpha, scale)

        words_in = ease((local - 0.15) / 0.25)
        sub_in = ease((local - 0.40) / 0.3)
        if window:
            for i in range(3):
                color = self.accent if local > 0.2 + i * 0.25 else (110, 110, 116)
                put(self.dot(color), -w / 2 + (26 + i * 20) * u, -h / 2 + 24 * u)
            put(icon_sprite(beat["icon"], int(80 * u)), 0, -h / 2 + 92 * u)
            put(text_sprite(tuple(title), title_size, 600), 0, -h / 2 + 158 * u, words_in)
            if sub:
                put(text_sprite(tuple(sub), sub_size, 400, color=(196, 196, 202)), 0, -h / 2 + 191 * u, sub_in)
            return
        put(icon_sprite(beat["icon"], int(54 * u)), -w / 2 + 46 * u, 0)
        x = -w / 2 + 88 * u
        put(text_sprite(tuple(title), title_size, 600), x + title_w / 2, -14 * u if sub else 0, words_in)
        if sub:
            put(text_sprite(tuple(sub), sub_size, 400, color=(196, 196, 202)), x + sub_w / 2, 18 * u, sub_in)

    def dot(self, color):
        size = max(4, int(12 * self.u))
        image = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
        ImageDraw.Draw(image).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=(*color, 255))
        return Sprite(image.resize((size, size), Image.LANCZOS))

    def draw_side(self, frame, beat, t, spot):
        u = self.u
        opacity, local, _ = self.in_out(beat, t, 0.25, 0.2)
        size = int(100 * u)
        sign = -1 if beat.get("slot", "left") == "left" else 1
        free = self.w / 2 - spot["head"] / 2
        cx = self.w / 2 + sign * max(self.w * 0.345, self.w / 2 - free / 2)
        cx = min(max(cx, size * 0.75), self.w - size * 0.75)
        cy = spot["top"] + spot["head"] * 0.62 + (1 - ease(local / 0.35)) * 26 * u
        scale = 0.8 + 0.2 * overshoot(local / 0.35)
        panel(frame, cx, cy, size * scale, size * scale, size * 0.23, self.accent, u, opacity, 0.8, 0.9)
        blit(frame, icon_sprite(beat["icon"], size), cx, cy, opacity, scale)
        label_size, label = wrap_fit(beat["title"], 24 * u, 600, self.w * 0.235, 2)
        blit(frame, text_sprite(tuple(label), label_size, 600, shadow=0.8),
             cx, cy + size * 0.5 + (10 + label_size * 0.57 * len(label)) * u,
             opacity * ease((local - 0.15) / 0.3))

    def draw_search(self, frame, beat, t, spot):
        """A query is typed, the button is pressed, and the answer unfolds."""
        u = self.u
        opacity, local, _ = self.in_out(beat, t, 0.25, 0.18)
        press = max(0.5, beat["key_at"] - beat["start"] - 0.12)
        typed = beat["lead"][:int(len(beat["lead"]) * min(1, local / max(0.3, press - 0.25)) + 0.999)]
        opened = ease((local - press) / 0.3)
        query_size, _ = wrap_fit(beat["lead"], 29 * u, 500, 330 * u)
        bar_w = max(330 * u, text_width(beat["lead"], query_size, 500) + 110 * u)
        bar_h = 76 * u
        w = bar_w + (max(470 * u, bar_w) - bar_w) * opened
        h = bar_h + 172 * u * opened
        cx, top = self.w / 2, spot["chest"] - bar_h / 2
        grow = 0.8 + 0.2 * overshoot(local / 0.35)
        cy = top + h / 2
        panel(frame, cx, cy, w * grow, h * grow, (38 - 12 * opened) * u, self.accent, u, opacity, 0.62)
        row = top + bar_h / 2
        left = cx - w / 2 + 28 * u
        shown = typed + ("|" if opened < 0.1 and int(local * 4) % 2 == 0 else "")
        if shown:
            sprite = text_sprite((shown,), query_size, 500)
            blit(frame, sprite, left + text_width(shown, query_size, 500) / 2, row, opacity)
        glass_x = cx + w / 2 - 40 * u
        near = max(0.0, 1 - abs(local - press) / 0.28)
        if near:
            size = int(64 * u)
            panel(frame, glass_x, row, size, size, size // 2, self.accent, u, opacity * near, 0.2, 1.6)
        blit(frame, icon_sprite("search", int(30 * u), tile=False), glass_x, row, opacity,
             1 - 0.2 * near)
        if press - 0.45 < local < press + 0.35:
            move = ease((local - press + 0.45) / 0.4)
            fade = min(1, (press + 0.35 - local) / 0.15)
            blit(frame, icon_sprite("hand", int(44 * u), tile=False),
                 glass_x + (10 + 30 * (1 - move)) * u, row + (24 + 90 * (1 - move)) * u, opacity * fade)
        if opened <= 0.3:
            return
        answer = ease((local - press - 0.15) / 0.3)
        y = top + bar_h + 84 * u
        line = int(top + bar_h)
        a, b = int(left), int(cx + w / 2 - 28 * u)
        frame[line:line + max(1, int(u)), a:b] = (
            frame[line:line + max(1, int(u)), a:b] * 0.7 + 255 * 0.3 * answer * opacity).astype(np.uint8)
        blit(frame, icon_sprite(beat["icon"], int(104 * u)), cx - w / 2 + 92 * u, y, answer * opacity,
             0.7 + 0.3 * overshoot((local - press - 0.1) / 0.35))
        divider = int(cx - w / 2 + 172 * u)
        half = int(56 * u * answer)
        if half > 1:
            frame[int(y) - half:int(y) + half, divider:divider + max(1, int(2 * u))] = self.accent
        text_w = w - 172 * u - 50 * u
        size, lines = wrap_fit(beat["big"], 38 * u, 700, text_w, 3)
        sprite = text_sprite(tuple(lines), size, 700, glow=self.accent, align="left")
        width = max(text_width(row_text, size, 700) for row_text in lines)
        blit(frame, sprite, divider + 24 * u + width / 2, y, answer * opacity)

    def draw_cta(self, frame, beat, t, spot):
        u = self.u
        local = t - beat["start"]
        rise = ease(local / 0.5)
        w, h = min(self.w * 0.84, 620 * u), self.h * 0.60
        top = max(spot["chest"] - 0.045 * self.h, 0.48 * self.h)
        top += (1 - rise) * (self.h - top)
        cx = self.w / 2
        panel(frame, cx, top + h / 2, w, h, 42 * u, self.accent, u, 1.0, 0.60)
        mark = int(28 * u)
        y = int(top + 17 * u)
        if y + 5 < self.h:
            frame[y:y + max(2, int(5 * u)), int(cx) - mark:int(cx) + mark] = 240
        y = top + 58 * u
        if beat["lead"]:
            size, lines = wrap_fit(beat["lead"], 27 * u, 400, w * 0.86)
            blit(frame, text_sprite(tuple(lines), size, 400, color=(222, 222, 226)), cx, y,
                 ease((local - 0.2) / 0.3))
        y += 62 * u
        title = beat["big"] if beat.get("plain") else "“" + beat["big"].strip("“”\"«»") + "”"
        size, lines = wrap_fit(title, 78 * u, 700, w * 0.88)
        if local > 0.25:
            self.sweep_title(frame, lines, size, cx, y, local - 0.25, period=1.5)
        contact = beat.get("contact")
        if contact:
            p = ease((local - 0.45) / 0.35)
            y += 92 * u
            size, lines = wrap_fit(contact, 36 * u, 600, w * 0.62)
            text_w = text_width(lines[0], size, 600)
            row_w = text_w + 116 * u
            panel(frame, cx, y, row_w, 70 * u, 35 * u, self.accent, u, p, 0.7)
            blit(frame, icon_sprite("chat", int(44 * u)), cx - row_w / 2 + 42 * u, y, p)
            blit(frame, text_sprite(tuple(lines), size, 600), cx + 28 * u, y, p)

    def draw(self, frame, t):
        active = [(i, b) for i, b in enumerate(self.beats) if b["start"] <= t < b["end"]]
        clean = frame.copy() if any(b["type"] == "hero" for _, b in active) else frame
        for index, beat in active:
            kind = beat["type"]
            if kind == "stat":
                return self.draw_stat(frame, beat, t)
            spot = self.place(index, frame)
            if kind in ("hero", "punch"):
                self.draw_title(frame, beat, t, spot, clean)
            elif kind == "search":
                self.draw_search(frame, beat, t, spot)
            elif kind == "cta":
                self.draw_cta(frame, beat, t, spot)
            elif kind == "side":
                self.draw_side(frame, beat, t, spot)
            else:
                self.draw_card(frame, beat, t, spot)
        self.draw_caption(frame, t)
        return frame


def output_size(width, height, long_edge):
    factor = long_edge / max(width, height)
    return tuple(max(2, int(round(v * factor / 2)) * 2) for v in (width, height))


def render(base, output, width, height, duration, words, beats, accent=None, captions=True,
           text_scale=1.0, preset="ultrafast", crf=23, progress=None, timeout=1500, scene_class=None, quality=None,
           points=(), **extra):
    """Blocking; run it in a thread. base already has the final cut, grade and audio."""
    scene = (scene_class or Neon)(width, height, words, beats, (accent or DEFAULT_ACCENT).lstrip("#"),
                                  captions, text_scale, **extra)
    overlay = transitions.Overlay(points, width, height, FPS)
    size = width * height * 3
    quiet = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "1",
             "-filter_threads", "1"]
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryFile() as errors:
        reader = writer = None
        try:
            reader = subprocess.Popen(
                [*quiet, "-i", str(base), "-an",
                 "-vf", f"scale={width}:{height}:flags=bicubic,fps={FPS}",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors)
            writer = subprocess.Popen(
                [item for item in quiet if item != "-nostdin"]
                + ["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
                   "-r", str(FPS), "-i", "-", "-i", str(base),
                   "-map", "0:v:0", "-map", "1:a:0?", "-c:a", "copy",
                   "-c:v", "libx264", "-preset", preset, *(quality or ["-crf", str(crf)]), "-threads", "1",
                   "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors)
            number = 0
            while True:
                data = reader.stdout.read(size)
                if len(data) < size:
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError("Neon render timed out")
                frame = np.frombuffer(data, np.uint8).reshape(height, width, 3).copy()
                frame = overlay.apply(scene.draw(frame, number / FPS), number / FPS)
                writer.stdin.write(frame.tobytes())
                number += 1
                if progress and number % FPS == 0:
                    progress(min(0.99, number / FPS / max(duration, 0.1)))
            writer.stdin.close()
            codes = reader.wait(timeout=30), writer.wait(timeout=180)
            if any(codes) or not number:
                raise RuntimeError(f"ffmpeg exit codes {codes}, frames {number}")
        except Exception as error:
            errors.seek(0)
            detail = errors.read()[-2000:].decode("utf-8", "replace")
            raise RuntimeError(f"Neon render failed: {error}. {detail}") from error
        finally:
            for process in (reader, writer):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait()
            for cached in (text_sprite, icon_sprite, panel_masks):
                cached.cache_clear()
            if hasattr(scene, "clear_caches"):
                scene.clear_caches()
