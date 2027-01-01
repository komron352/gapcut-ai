"""OSONI "studio" edit styles: gold, studio, glow, poster, sale and store.

They reuse the planning, speaker mask and drawing tools of neon_style.py, but every
style has its own typography, full-screen scenes, cards and call to action.
"""

import math
import random
from functools import lru_cache
from itertools import combinations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import neon_style as base
from neon_style import Sprite, blit, ease, icon_sprite, motion_blur, overshoot

FONTS = base.ASSETS.parent / "studio"
STYLES = ("gold", "studio", "glow", "poster", "sale", "store")
# These beats carry their own text, so captions and stock footage make room for them.
TEXT_BEATS = base.BEAT_TYPES
# Every n-th caption gets a big key word.
RATES = {"studio": 1, "glow": 2, "gold": 3, "poster": 3, "sale": 3, "store": 2}
# Text animations offered in the app, by the names the other styles use.
REVEALS = {"slide_up": "rise", "pop_up": "pop", "blur_reveal": "blur", "tracking": "letters",
           "typewriter": "type", "flash": "flash", "mask_reveal": "wipe"}
WHITE, INK = (255, 255, 255), (18, 18, 24)

# file, variation axes for a weight, fallback face for letters the font does not have
FACES = {
    "sans": (base.ASSETS / "Inter.ttf", lambda w: [28, w], None),
    "italic": (FONTS / "InterItalic.ttf", lambda w: [28, w], "sans"),
    "tall": (FONTS / "Oswald.ttf", lambda w: [min(700, w)], "sans"),
    "tech": (FONTS / "Tektur.ttf", lambda w: [100, w], "sans"),
    "wide": (FONTS / "Montserrat.ttf", lambda w: [w], "sans"),
    "serif": (FONTS / "Lora.ttf", lambda w: [min(700, w)], "sans"),
    # Great Vibes has no Tajik letters: such words are set in Lora Italic.
    "script": (FONTS / "GreatVibes.ttf", None, "serif"),
}


@lru_cache(maxsize=128)
def face(name, size, weight):
    path, axes, _ = FACES[name]
    result = ImageFont.truetype(str(path), max(8, int(size)))
    if axes:
        result.set_variation_by_axes(axes(weight))
    return result


@lru_cache(maxsize=2048)
def _drawable(name, ch):
    if ch.isspace():
        return True
    font = face(name, 40, 600)
    box, mask = font.getmask("\U0010FFFF"), font.getmask(ch)
    return mask.size != box.size or bytes(mask) != bytes(box)


def usable_face(name, text):
    while FACES[name][2] and not all(_drawable(name, ch) for ch in text):
        name = FACES[name][2]
    return name


def mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


# =========================================================
# TEXT
# =========================================================

class Look:
    """Typography of one row."""

    def __init__(self, font, size, weight=700, color=WHITE, color2=None, glow=None, shadow=0.5,
                 sx=1.0, sy=1.0, upper=None, lead=1.0, track=0.0, grad=None, box=None, reveal="wipe"):
        self.font, self.size, self.weight = font, size, weight
        self.color, self.color2, self.glow, self.shadow = color, color2, glow, shadow
        self.sx, self.sy, self.upper, self.lead, self.track = sx, sy, upper, lead, track
        # grad: "h" or "v" runs from color to color2; box: colour of the plate behind the row;
        # reveal: how the words come out, see Studio.draw_row
        self.grad, self.box, self.reveal = grad, box, reveal

    def case(self, text):
        if self.upper is None:
            return text
        if self.upper == "cap":
            return text[:1].upper() + text[1:].lower()
        return text.upper() if self.upper else text.lower()

    def resolved(self, text):
        name = usable_face(self.font, text)
        # Replacement faces are wider and heavier than the script they stand in for.
        factor = 0.62 if self.font == "script" and name != "script" else 1.0
        return name, factor

    def width(self, text, size):
        name, factor = self.resolved(text)
        return (face(name, size * factor, self.weight).getlength(text) + self.track * size * len(text)) * self.sx


@lru_cache(maxsize=160)
def _row_sprite(text, size, name, weight, color, color2, glow, shadow, sx, sy, track, grad=None):
    font = face(name, size, weight)
    pad = int(size * (0.75 if glow else 0.42)) + 3
    width = int(font.getlength(text) + track * size * len(text)) + 4
    height = int(size * 1.5)
    mask = Image.new("L", (width + pad * 2, height + pad * 2), 0)
    pen = ImageDraw.Draw(mask)
    if track:
        x = pad
        for ch in text:
            pen.text((x, pad + height / 2), ch, fill=255, font=font, anchor="lm")
            x += font.getlength(ch) + track * size
    else:
        pen.text((pad, pad + height / 2), text, fill=255, font=font, anchor="lm")
    if sx != 1 or sy != 1:
        mask = mask.resize((int(mask.width * sx), int(mask.height * sy)), Image.LANCZOS)
    front = np.asarray(mask, np.float32) / 255
    if glow:
        near = np.asarray(mask.filter(ImageFilter.GaussianBlur(size * 0.09)), np.float32) / 255
        far = np.asarray(mask.filter(ImageFilter.GaussianBlur(size * 0.24)), np.float32) / 255
        back, tint = np.clip(near * 0.55 + far * 0.8, 0, 1), glow
    else:
        back = np.asarray(mask.filter(ImageFilter.GaussianBlur(max(1, size * 0.10))), np.float32) / 255 * shadow
        tint = (0, 0, 0)
    top = np.asarray(color, np.float32)
    if color2:
        # A soft diagonal sheen, close to metal or satin.
        h, w = front.shape
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        if grad == "h":
            k = np.clip((x - pad * sx) / max(1, w - 2 * pad * sx), 0, 1)
        elif grad == "v":
            k = np.clip((y / h - 0.3) / 0.4, 0, 1)
        else:
            k = 0.5 + 0.5 * np.cos((x / max(h, 1) * 1.1 + y / max(h, 1) * 2.4) * 2.2)
        top = top + (np.asarray(color2, np.float32) - top) * k[..., None]
    alpha = front + back * (1 - front)
    rgb = top * front[..., None] + np.asarray(tint, np.float32) * (back * (1 - front))[..., None]
    rgb /= np.maximum(alpha, 1e-3)[..., None]
    sprite = Sprite(Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), "RGBA"))
    sprite.pad = int(pad * sx)
    return sprite


def row_sprite(text, look, size):
    name, factor = look.resolved(text)
    return _row_sprite(text, int(size * factor), name, look.weight, look.color, look.color2,
                       look.glow, look.shadow, look.sx, look.sy, look.track, look.grad)


def piece(sprite, a, b):
    """Columns a..b of a sprite, without copying."""
    part = Sprite.__new__(Sprite)
    part.rgb, part.a = sprite.rgb[:, a:b], sprite.a[:, a:b]
    part.h, part.w = part.a.shape
    return part


@lru_cache(maxsize=48)
def _soft_row(text, look_key, size, radius, light):
    """The row out of focus; light: a bloom in a bright tone instead of the real colours."""
    sprite = row_sprite(text, _LOOKS_BY_ID[look_key], size)
    solid = (sprite.a * 255).astype(np.uint8)
    blurred = np.asarray(Image.fromarray(solid).filter(ImageFilter.GaussianBlur(radius)), np.float32) / 255
    copy = Sprite.__new__(Sprite)
    copy.w, copy.h = sprite.w, sprite.h
    if light:
        copy.rgb = np.broadcast_to(np.float32(light), sprite.rgb.shape)
        copy.a = np.clip(blurred * 1.5, 0, 1)
    else:
        color = Image.fromarray((sprite.rgb * sprite.a[..., None]).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius))
        copy.rgb = np.asarray(color, np.float32) / np.maximum(blurred, 0.02)[..., None]
        copy.a = blurred
    return copy


_LOOKS_BY_ID = {}


def soft_row(text, look, size, radius, light=None):
    _LOOKS_BY_ID[id(look)] = look
    return _soft_row(text, id(look), size, max(1, int(radius)), light)


class Row:
    """words: [(text, time at which it appears)]"""

    def __init__(self, words, look, dx=0.0, align="center"):
        self.words = [(look.case(text), at) for text, at in words if text]
        self.look, self.dx, self.align = look, dx, align
        self.size = look.size

    @property
    def text(self):
        return " ".join(text for text, _ in self.words)

    def height(self):
        return self.size * self.look.sy * self.look.lead

    def width(self):
        return self.look.width(self.text, self.size)


def _balanced(row, limit):
    """Fewest lines that fit, with the longest line as short as possible."""
    words, count = row.words, len(row.words)
    for lines in range(2, count + 1):
        best = None
        for cuts in combinations(range(1, count), lines - 1):
            edges = (0, *cuts, count)
            parts = [words[a:b] for a, b in zip(edges, edges[1:])]
            widest = max(row.look.width(" ".join(w for w, _ in part), row.size) for part in parts)
            if best is None or widest < best[0]:
                best = (widest, parts)
        if best[0] <= limit or lines == count or lines == 4:
            return best[1]
    return [words]


def fit_rows(rows, limit, wrap=True):
    """Wrap small rows, shrink big ones."""
    result = []
    for row in rows:
        if not row.words:
            continue
        if wrap and row.width() > limit and len(row.words) > 1:
            for part in _balanced(row, limit):
                result.append(Row(part, row.look, row.dx, row.align))
                result[-1].size = row.size
        else:
            result.append(row)
    for row in result:
        wide = row.width()
        if wide > limit:
            row.size *= limit / wide
    return result


def timed(text, at, step=0.0):
    return [(word, at + i * step) for i, word in enumerate(str(text or "").split())]


# =========================================================
# SHAPES
# =========================================================

def _shape(w, h, paint, blur=0, angle=0):
    """Draw 2x larger and reduce, so edges stay smooth."""
    image = Image.new("RGBA", (int(w) * 2, int(h) * 2), (0, 0, 0, 0))
    paint(ImageDraw.Draw(image), 2)
    if angle:
        image = image.rotate(angle, Image.BICUBIC, expand=True)
    image = image.resize((max(1, image.width // 2), max(1, image.height // 2)), Image.LANCZOS)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    return Sprite(image)


@lru_cache(maxsize=48)
def box_sprite(w, h, radius, fill, line=None, line_width=0, angle=0, blur=0):
    edge = 4 + int(blur * 3)

    def paint(pen, k):
        pen.rounded_rectangle((edge * k, edge * k, (w + edge) * k - 1, (h + edge) * k - 1), radius * k, fill=fill,
                              outline=line, width=int(line_width * k))
    return _shape(w + edge * 2, h + edge * 2, paint, blur, angle)


@lru_cache(maxsize=32)
def label_sprite(text, look_key, size, fill, pad_x, pad_y, angle, icon=None):
    """Text on a rounded label, optionally tilted."""
    look = LABEL_LOOKS[look_key]
    name, _ = look.resolved(text)
    font = face(name, size, look.weight)
    text_w = font.getlength(text) * look.sx
    lead = int(size * 1.45) if icon else 0
    w, h = int(text_w + pad_x * 2 + lead), int(size * look.sy * 1.15 + pad_y * 2)
    k = 2
    image = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle((0, 0, w * k - 1, h * k - 1), h * k // 2, fill=fill)
    letters = Image.new("L", (int(font.getlength(text)) * k + 8, int(size * 1.5) * k), 0)
    ImageDraw.Draw(letters).text((2, letters.height / 2), text, fill=255, font=face(name, size * k, look.weight), anchor="lm")
    letters = letters.resize((int(letters.width * look.sx), int(letters.height * look.sy)), Image.LANCZOS)
    image.paste(Image.new("RGBA", letters.size, (*look.color, 255)),
                (int((pad_x + lead) * k), (h * k - letters.height) // 2), letters)
    if icon:
        badge = _round_icon(icon, int(size * 1.15 * k))
        image.alpha_composite(badge, (int(pad_x * 0.8 * k), (h * k - badge.height) // 2))
    if angle:
        image = image.rotate(angle, Image.BICUBIC, expand=True)
    return Sprite(image.resize((image.width // k, image.height // k), Image.LANCZOS))


LABEL_LOOKS = {
    "tall": Look("tall", 1, 600, sy=1.15),
    "ink": Look("wide", 1, 800, color=INK, sx=1.08),
    "white": Look("wide", 1, 600, sx=1.1),
    "italic": Look("italic", 1, 800, color=INK),
}


def _round_icon(color, size):
    """A chat badge in a plain circle (no messenger logo)."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.ellipse((0, 0, size - 1, size - 1), fill=color)
    a, b = size * 0.25, size * 0.75
    pen.rounded_rectangle((a, size * 0.28, b, size * 0.64), size * 0.12, fill=WHITE)
    pen.polygon([(size * 0.33, size * 0.6), (size * 0.33, size * 0.78), (size * 0.52, size * 0.62)], fill=WHITE)
    return image


@lru_cache(maxsize=16)
def tinted_icon(name, size, color):
    sprite = icon_sprite(name, size, tile=False)
    copy = Sprite.__new__(Sprite)
    copy.rgb = np.broadcast_to(np.asarray(color, np.float32), sprite.rgb.shape)
    copy.a, copy.w, copy.h = sprite.a, sprite.w, sprite.h
    return copy


def round_mask(w, h, radius):
    mask = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), radius * 2, fill=255)
    return mask.resize((w, h), Image.LANCZOS)


def vertical(w, h, top, bottom):
    k = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    colors = np.asarray(top, np.float32) * (1 - k) + np.asarray(bottom, np.float32) * k
    return np.broadcast_to(colors, (h, w, 3)).astype(np.uint8).copy()


# =========================================================
# PLAN
# =========================================================

def adapt(beats, style):
    """Turn the neon beats into the ones these styles draw."""
    result = []
    for beat in beats:
        beat = dict(beat)
        if beat["type"] == "search":
            beat["type"] = "hero"
            beat["big"] = beat["big"].upper()
        elif beat["type"] == "side":
            beat.update(type="pill", sub="")
        result.append(beat)
    kept = []
    for i, beat in enumerate(result):
        if i + 1 < len(result):
            beat["end"] = min(beat["end"], result[i + 1]["start"])
        if beat["type"] == "cta" or beat["end"] - beat["start"] >= 0.7:
            kept.append(beat)
    return kept


def phrase_groups(words, beats):
    """Captions between the beats, up to five words each."""
    blocked = [(b["start"], b["end"]) for b in beats]
    free, groups = [], []
    for word in words:
        middle = (word["start"] + word["end"]) / 2
        if any(a <= middle < b for a, b in blocked):
            if free:
                groups.append(free)
                free = []
        else:
            free.append(word)
    if free:
        groups.append(free)
    result = []
    for group in groups:
        for a, b in base.split_groups(group, 5):
            part = group[a:b + 1]
            result.append({"words": part, "start": part[0]["start"] - 0.04, "end": part[-1]["end"] + 0.5})
    # A lone "аст" or "ва" left over between two beats only distracts.
    result = [r for r in result if len(r["words"]) > 1 or (
        len(base._bare(r["words"][0]["word"])) > 3 and r["words"][0]["word"].lower() not in base.SMALL_WORDS)]
    return result


# =========================================================
# COMPOSITOR
# =========================================================

class Studio(base.Neon):
    def __init__(self, width, height, words, beats, accent, captions=True, text_scale=1.0,
                 style="gold", raw_spans=(), reveal=None):
        super().__init__(width, height, words, beats, accent, False, text_scale)
        self.style, self.raw_spans = style, raw_spans
        self.reveal = reveal  # chosen by the user; otherwise every row has its own
        self.k = self.u * text_scale
        self.looks = self._looks()
        self.phrases = self._phrases() if captions else []
        self.shade = self._shade()
        self.cache = {}
        self.stage = None

    @staticmethod
    def clear_caches():
        clear_caches()

    # --- style tables ---------------------------------------------------

    def _looks(self):
        k, a = self.k, self.accent
        rich, light = mix(a, (0, 0, 0), 0.14), mix(a, WHITE, 0.45)
        grey = (196, 194, 198)
        # small: ordinary words, big: main word, alt: second main word, post: words after it
        return {
            "gold": {
                "small": Look("italic", 35 * k, 500, (206, 204, 206), lead=1.02, upper=False),
                "big": Look("italic", 70 * k, 800, WHITE, (168, 166, 172), upper=True, lead=0.92),
                "alt": Look("italic", 64 * k, 900, rich, mix(a, (0, 0, 0), 0.32), upper=True, lead=0.92),
                "post": Look("italic", 46 * k, 600, grey, (150, 148, 154), lead=1.0, upper=False),
            },
            "studio": {
                "small": Look("sans", 40 * k, 700, INK, shadow=0.0, lead=1.15),
                "big": Look("tall", 112 * k, 700, rich, light, shadow=0.16, sy=1.42, sx=0.95, upper=True, lead=0.92),
                "alt": Look("tall", 112 * k, 700, rich, light, shadow=0.16, sy=1.42, sx=0.95, upper=True, lead=0.92),
                "post": Look("sans", 54 * k, 700, rich, light, shadow=0.14, upper=True, lead=1.1),
            },
            "glow": {
                "small": Look("sans", 39 * k, 700, WHITE, shadow=0.85, lead=0.94, track=-0.045),
                "big": Look("sans", 98 * k, 800, WHITE, glow=(190, 190, 200), upper=True, lead=0.96, track=-0.05),
                "alt": Look("serif", 80 * k, 700, a, glow=a, upper=False, lead=1.0),
                "post": Look("sans", 41 * k, 700, WHITE, shadow=0.85, lead=0.94, track=-0.045),
            },
            "poster": {
                "small": Look("wide", 27 * k, 700, WHITE, shadow=0.6, lead=1.1),
                "big": Look("tall", 104 * k, 700, mix(a, (0, 0, 0), 0.2), shadow=0.35, sy=1.45, sx=0.86, upper=True, lead=0.94),
                "alt": Look("tall", 104 * k, 700, WHITE, (214, 214, 214), shadow=0.35, sy=1.45, sx=0.86, upper=True, lead=0.94),
                "post": Look("wide", 27 * k, 700, WHITE, shadow=0.6, lead=1.1),
            },
            "sale": {
                "small": Look("wide", 32 * k, 600, WHITE, shadow=0.75, sx=1.28, lead=1.08),
                "big": Look("wide", 72 * k, 900, WHITE, (196, 200, 206), glow=None, sx=1.24, upper=True, lead=0.95),
                "alt": Look("script", 84 * k, 600, WHITE, shadow=0.8, upper="cap", lead=0.72),
                "post": Look("wide", 42 * k, 700, a, glow=a, sx=1.22, upper=False, lead=1.0),
            },
            "store": {
                "small": Look("wide", 31 * k, 600, WHITE, shadow=0.85, sx=1.3, lead=1.06),
                "big": Look("tech", 88 * k, 700, WHITE, mix(a, (150, 156, 164), 0.55), shadow=0.6, upper=True, lead=0.94),
                "alt": Look("script", 88 * k, 600, WHITE, shadow=0.85, upper="cap", lead=0.70),
                "post": Look("wide", 35 * k, 600, WHITE, shadow=0.85, sx=1.3, lead=1.0),
            },
        }[self.style]

    def _shade(self):
        """Per-pixel brightness that gives the footage the mood of the style."""
        if self.style == "studio":
            return None
        y, x = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        y, x = y / self.h, x / self.w
        down = np.clip((y - 0.45) / 0.55, 0, 1)
        edge = np.clip(np.hypot((x - 0.5) * 1.15, y - 0.5) * 1.5 - 0.45, 0, 1)
        level = {
            "gold": 0.94 - 0.62 * down ** 1.3, "glow": 0.98 - 0.30 * edge - 0.16 * down,
            "poster": 0.90 - 0.42 * edge, "sale": 1.0 - 0.45 * edge,
            "store": 1.0 - 0.72 * down ** 1.7,
        }[self.style]
        return (np.clip(level, 0.2, 1) * 256).astype(np.uint16)[..., None]

    def _phrases(self):
        """Captions as short composed blocks between the beats."""
        blocked = [(b["start"], b["end"]) for b in self.beats]
        result = phrase_groups(self.words, self.beats)
        for i, item in enumerate(result):
            if i + 1 < len(result):
                item["end"] = min(item["end"], result[i + 1]["start"])
            for a, b in blocked:
                if item["start"] < a < item["end"]:
                    item["end"] = a
            item["rows"] = self._caption_rows(item["words"], i)
        return result

    def _caption_rows(self, words, number):
        looks = self.looks
        pairs = [(w["word"].strip(" .,;:!?—-"), w["start"] - 0.04) for w in words]
        pairs = [p for p in pairs if p[0]]
        if not pairs:
            return []
        rate = RATES[self.style]
        if number % rate or len(words) < 2 or len(pairs) != len(words):
            return [Row(pairs, looks["small"])]
        key, last = base._key_range(words, 0, len(words) - 1, 14)
        return self.compose(pairs[:key], pairs[key:last + 1], pairs[last + 1:], number // rate)

    def compose(self, before, big, after, variant=0):
        """Rows of one block: small lead, strong word(s), remaining words."""
        looks, style, k = self.looks, self.style, self.k
        rows = [Row(before, looks["small"])]
        words = [p for p in big if p[0]]
        half = max(1, len(words) // 2)
        two = len(words) > 1
        if style == "gold":
            if two:
                rows += [Row(words[:half], looks["big"], -18 * k), Row(words[half:], looks["alt"], 46 * k)]
            else:
                rows.append(Row(words, looks["alt" if variant % 2 == 0 else "big"]))
        elif style in ("sale", "store"):
            if two:
                rows += [Row(words[:half], looks["big"]), Row(words[half:], looks["alt"], 60 * k)]
            else:
                hot = style == "sale" and variant % 2
                rows.append(Row(words, looks["post"] if hot else looks["big"]))
                if hot:
                    rows[-1].size *= 1.35
        elif style == "glow":
            rows.append(Row(words, looks["alt"] if variant % 2 else looks["big"]))
        elif style == "poster" and two:
            rows += [Row(words[:half], looks["big"], -6 * k), Row(words[half:], looks["alt"], 6 * k)]
        else:
            rows.append(Row(words, looks["big"]))
        rows.append(Row(after, looks["post"]))
        return [r for r in rows if r.words]

    # --- text blocks ----------------------------------------------------

    def block(self, frame, rows, cx, cy, t, opacity=1.0, limit=0.86, keep=None, anchor="middle", tall=0.42, top=None):
        """Draw rows as one tight group. Every word appears when it is spoken."""
        key = (id(rows), round(limit, 3))
        fitted = self.cache.get(key)
        if fitted is None:
            fitted = fit_rows(rows, self.w * limit)
            total = sum(r.height() for r in fitted)
            room = tall * self.h
            if top is not None:
                room = min(room, max(0.16 * self.h, 0.93 * self.h - top))
            if total > room:
                for row in fitted:
                    row.size *= room / total
            self.cache[key] = fitted
            self.cache[("rows", id(rows))] = rows  # keeps the id alive
        total = sum(r.height() for r in fitted)
        y = {"middle": cy - total / 2, "top": cy, "bottom": cy - total}[anchor]
        if top is not None:
            y = max(y, top)  # stay below the chin
        y = min(max(y, 0.03 * self.h), max(0.03 * self.h, 0.95 * self.h - total))
        for row in fitted:
            size, height = row.size, row.height()
            local = t - row.words[0][1]
            if local >= 0:
                sprite = row_sprite(row.text, row.look, size)
                span = sprite.w - 2 * sprite.pad
                if row.align == "left":
                    x = cx + span / 2
                else:
                    edge = max(0.0, self.w * 0.48 - span / 2)
                    x = cx + min(edge, max(-edge, row.dx))
                self.draw_row(frame, row, sprite, x, y + height / 2, t, opacity, keep)
            y += height
        return total

    def draw_row(self, frame, row, sprite, x, y, t, opacity, keep):
        """One row; the newest words are still on their way in."""
        u, look, size = self.u, row.look, row.size
        first, last = row.words[0][1], row.words[-1][1]
        if look.box:
            span = sprite.w - 2 * sprite.pad
            plate = box_sprite(int(span + size * 0.5), int(size * look.sy * 1.16), int(size * 0.16), (*look.box, 255))
            p = ease((t - first) / 0.26)
            columns = np.clip((p * 1.1 - np.linspace(0, 1, plate.w, dtype=np.float32)) * plate.w / 8, 0, 1)
            blit(frame, plate, x, y, opacity, weight=None if p >= 1 else columns, keep=keep)
        mode = self.reveal or look.reveal
        length = {"letters": 0.45, "type": 0.05, "flash": 0.5, "pop": 0.3, "blur": 0.32}.get(mode, 0.26)
        letters = len(row.text)
        if mode == "wipe" or t - last > length + (0.045 * letters if mode == "type" else 0.05):
            weight, slide = self._reveal(row, sprite, t) if mode == "wipe" else (None, 0.0)
            return blit(frame, sprite, x, y + slide * u, opacity, weight=weight, keep=keep)
        key, left = ("edges", id(row)), x - sprite.w / 2
        if key not in self.cache:
            self.cache[key] = self._edges(row, sprite, mode in ("letters", "type"))
            self.cache[("row", id(row))] = row
        for a, b, at, number, place in self.cache[key]:
            local = t - at
            if local <= 0 or b - a < 1:
                continue
            p, cx = ease(local / length), left + (a + b) / 2
            if mode == "type":
                if local >= number * 0.045:
                    blit(frame, piece(sprite, a, b), cx, y, opacity, keep=keep)
            elif mode == "letters":
                spread = (1 - p) * 0.55 * size
                room = max(0.0, self.w * 0.49 - sprite.w / 2 + sprite.pad)
                spread = min(spread, 2 * room / max(1, letters))
                blit(frame, piece(sprite, a, b), cx + place * spread, y, opacity * p, keep=keep)
            elif mode == "pop":
                blit(frame, piece(sprite, a, b), cx, y, opacity * min(1, p * 1.5), 0.55 + 0.45 * overshoot(local / length), keep=keep)
            elif mode == "blur":
                shift, sharp = (1 - p) * size * 0.55, ease((local - length * 0.3) / (length * 0.7))
                if sharp < 1:
                    haze = soft_row(row.text, look, size, size * 0.11)
                    blit(frame, piece(haze, a, b), cx + shift, y, opacity * p * (1 - sharp), keep=keep)
                blit(frame, piece(sprite, a, b), cx + shift, y, opacity * sharp, keep=keep)
            elif mode == "flash":
                heat = 1 - ease(local / length)
                blit(frame, piece(sprite, a, b), cx, y, opacity * min(1, local / 0.1), keep=keep)
                tone = mix(look.color, WHITE, 0.75)
                blit(frame, piece(soft_row(row.text, look, size, size * 0.1, tone), a, b), cx, y, opacity * heat, keep=keep)
            else:  # rise
                blit(frame, piece(sprite, a, b), cx, y + (1 - p) * size * 0.38, opacity * p, keep=keep)

    def _edges(self, row, sprite, letters):
        """Columns of every word (or letter): start, end, time, number inside the word, place from the centre."""
        result, done, size = [], "", row.size
        count = len(row.text)
        for i, (word, at) in enumerate(row.words):
            if done:
                done += " "
            for n, part in enumerate(word if letters else [word]):
                a = sprite.pad + row.look.width(done, size) if done else 0
                place = len(done) + len(part) / 2 - count / 2
                done += part
                last = len(done) == count
                b = sprite.w if last else sprite.pad + row.look.width(done, size)
                if not letters and not last:
                    b += row.look.width(" ", size) / 2
                if not letters and i:
                    a -= row.look.width(" ", size) / 2
                result.append((max(0, int(a)), min(sprite.w, int(b)), at, n, place))
        return result

    def _reveal(self, row, sprite, t):
        full = row.look.width(row.text, row.size)
        weight = np.zeros(sprite.w, np.float32)
        axis = np.arange(sprite.w, dtype=np.float32) - sprite.pad
        done, newest = "", 0.0
        for i, (word, at) in enumerate(row.words):
            left = row.look.width(done + " ", row.size) if done else 0.0
            done = (done + " " + word).strip()
            right = row.look.width(done, row.size)
            p = (t - at) / 0.24
            if p <= 0:
                continue
            newest = at
            a = left - (1e9 if i == 0 else row.size * 0.10)
            b = right + (1e9 if i == len(row.words) - 1 else row.size * 0.10)
            inside = (axis >= a) & (axis < b)
            # A soft edge runs through the word, as in a mask reveal.
            sweep = np.clip((ease(p) * (right - left + row.size) - (axis - left)) / (row.size * 0.6) , 0, 1)
            weight = np.where(inside, np.maximum(weight, sweep * min(1, p * 1.6 + 0.2)), weight)
        if t - row.words[-1][1] > 0.5 or full <= 0:
            return None, 0.0
        slide = (1 - ease((t - newest) / 0.24)) * (10 if len(row.words) == 1 else 4)
        return weight, slide

    # --- decoration -----------------------------------------------------

    def pixels(self, frame, t, spots, seed=3, strength=1.0):
        """Small flickering squares in the accent colour."""
        rng = random.Random(seed)
        size = int(26 * self.u)
        for x, y in spots:
            for _ in range(6):
                dx, dy = rng.randint(-2, 2), rng.randint(-1, 1)
                phase, speed = rng.random() * 6.28, rng.uniform(1.2, 2.6)
                level = max(0.0, math.sin(t * speed + phase)) * rng.uniform(0.35, 1.0) * strength
                x0, y0 = int(x * self.w) + dx * size, int(y * self.h) + dy * size
                if level < 0.05 or x0 < 0 or y0 < 0 or x0 + size > self.w or y0 + size > self.h:
                    continue
                area = frame[y0:y0 + size, x0:x0 + size].astype(np.float32)
                color = np.asarray(mix(self.accent, WHITE, 0.15), np.float32)
                frame[y0:y0 + size, x0:x0 + size] = (area + (color - area) * 0.8 * level).astype(np.uint8)

    def rays(self, frame, cx, cy, t, grow):
        """Thin star that slowly turns next to the text."""
        size = int(250 * self.u)
        color = (*mix(self.accent, (160, 200, 40), 0.35), 255)

        def paint(pen, k):
            middle = size * k / 2
            for i in range(5):
                angle = t * 0.25 + i * math.tau / 5
                radius = middle * 0.94 * grow * (0.75 + 0.25 * math.sin(i * 2.1 + t))
                side = angle + math.pi / 2
                w = 2.6 * self.u * k
                pen.polygon([(middle + w * math.cos(side), middle + w * math.sin(side)),
                             (middle + radius * math.cos(angle), middle + radius * math.sin(angle)),
                             (middle - w * math.cos(side), middle - w * math.sin(side))], fill=color)
        blit(frame, _shape(size, size, paint), cx, cy, 0.9)

    def flash(self, frame, local, color, length=0.42):
        """Light leak that fades after a cut."""
        p = local / length
        if not 0 <= p < 1:
            return frame
        k = np.linspace(0, 1, self.h, dtype=np.float32)[:, None, None]
        tint = np.asarray(mix(color, WHITE, 0.55), np.float32) * (1 - k) + np.asarray(color, np.float32) * k
        power = (1 - p) ** 2 * 0.95
        return np.clip(frame * (1 - power) + tint * power, 0, 255).astype(np.uint8)

    def enter(self, frame, card, beat, t):
        """Move between the footage and a full-screen scene."""
        local, left = t - beat["start"], beat["end"] - t
        if self.style in ("gold", "studio"):
            whip = 0.22
            if local >= whip and left >= whip:
                return card
            if local < whip:
                p, old, new = ease(local / whip), frame, card
            else:
                p, old, new = 1 - ease(left / whip), card, frame
            shift = int(self.w * min(1.0, max(0.0, p)))
            return motion_blur(np.concatenate([old[:, shift:], new[:, :shift]], axis=1), math.sin(math.pi * p))
        color = {"glow": (255, 214, 150), "sale": (190, 236, 255), "store": (150, 196, 255)}.get(self.style, WHITE)
        return self.flash(card, local, color, 0.3)

    def icon_tile(self, name, size, fill, color=WHITE):
        key = ("tile", name, size, fill, color)
        if key not in self.cache:
            image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            body = Image.fromarray(vertical(size, size, mix(fill, WHITE, 0.16), mix(fill, (0, 0, 0), 0.08)))
            image.paste(body, (0, 0), round_mask(size, size, int(size * 0.2)))
            inner = int(size * 0.5)
            icon = tinted_icon(name, inner, color)
            art = Image.fromarray(np.dstack([icon.rgb, icon.a * 255]).astype(np.uint8), "RGBA")
            image.alpha_composite(art, ((size - inner) // 2, (size - inner) // 2))
            self.cache[key] = Sprite(image)
        return self.cache[key]

    # --- full-screen scenes ---------------------------------------------

    def backdrop(self, name):
        """Still background of a scene, painted once."""
        if name in self.cache:
            return self.cache[name]
        w, h, u, a = self.w, self.h, self.u, self.accent
        if name == "gold":
            image = vertical(w, h, (24, 22, 30), (18, 17, 23))
        elif name == "yellow":
            image = vertical(w, h, mix(a, (0, 0, 0), 0.08), mix(a, (0, 0, 0), 0.22))
        elif name == "night":
            y, x = np.mgrid[0:h, 0:w].astype(np.float32)
            glow = np.exp(-(((x / w - 0.5) / 0.55) ** 2 + ((y / h - 0.45) / 0.35) ** 2))[..., None]
            image = (np.float32((8, 8, 8)) + np.float32(mix(a, (40, 36, 30), 0.8)) * 0.45 * glow).astype(np.uint8)
        elif name == "stage":
            y, x = np.mgrid[0:h, 0:w].astype(np.float32)
            dist = np.hypot(x - w / 2, (y - h * 0.42)) / (70 * u)
            ring = (np.cos(dist * math.tau) > 0.93) * np.exp(-dist / 5) * 5
            image = np.clip(vertical(w, h, (229, 230, 242), (221, 222, 236)).astype(np.float32) + ring[..., None], 0, 255)
            image = image.astype(np.uint8)
        elif name == "stripes":
            y, x = np.mgrid[0:h, 0:w]
            lines = ((x + y) // max(2, int(4 * u)) % 2)[..., None]
            image = (vertical(w, h, (18, 46, 48), (12, 34, 37)).astype(np.int16) + lines * 7).astype(np.uint8)
            light = Image.new("L", (w, h), 0)
            pen = ImageDraw.Draw(light)
            pen.polygon([(0, 0), (w * 0.33, 0), (w * 0.2, h * 0.17), (0, h * 0.17)], fill=46)
            pen.rectangle((w * 0.77, h * 0.04, w * 0.9, h * 0.17), fill=40)
            pen.polygon([(w, h * 0.66), (w, h * 0.8), (w * 0.64, h * 0.94), (w * 0.7, h * 0.78)], fill=38)
            glow = np.asarray(light.filter(ImageFilter.GaussianBlur(9 * u)), np.float32)[..., None] / 255
            image = (image + (255 - image) * glow).astype(np.uint8)
        elif name == "sky":
            image = np.full((h, w, 3), 252, np.uint8)
            canvas = Image.fromarray(image)
            ImageDraw.Draw(canvas).polygon([(0, h * 0.64), (w, h * 0.72), (w, h), (0, h)], fill=(70, 190, 246))
            image = np.asarray(canvas).copy()
        else:  # grid
            image = np.full((h, w, 3), 252, np.uint8)
            step, line = int(46 * u), max(1, int(1.6 * u))
            y, x = np.mgrid[0:h, 0:w]
            lines = ((x - w // 2) % step < line) | ((y - h // 2) % step < line)
            fade = np.clip(1.5 - np.maximum(np.abs(x / w - 0.5) / 0.26, np.abs(y / h - 0.47) / 0.26), 0, 1)
            image = (image - (lines * fade * 130)[..., None]).astype(np.uint8)
            if name == "grid_star":
                for cx, cy, r, turn in ((0.11, 0.03, 120, 0.2), (0.93, 0.93, 150, 0.5)):
                    def paint(pen, k, r=r * u, turn=turn):
                        points = [(r * k + r * k * (1 if i % 2 == 0 else 0.45) * math.sin(turn + i * math.pi / 5),
                                   r * k - r * k * (1 if i % 2 == 0 else 0.45) * math.cos(turn + i * math.pi / 5))
                                  for i in range(10)]
                        pen.polygon(points, fill=(*mix(a, (10, 60, 220), 0.6), 255))
                    blit(image, _shape(2 * r * u, 2 * r * u, paint, 5 * u), cx * w, cy * h)
            else:
                for cx, cy, r in ((0.08, 0.14, 210), (0.99, 0.29, 70), (0.22, 0.8, 62)):
                    ball = vertical(int(2 * r * u), int(2 * r * u), (16, 62, 122), (190, 216, 246))
                    art = Image.fromarray(ball).convert("RGBA")
                    art.putalpha(round_mask(art.width, art.height, art.width // 2))
                    blit(image, Sprite(art.filter(ImageFilter.GaussianBlur(3 * u))), cx * w, cy * h)
        self.cache[name] = image
        return image

    def scene_rows(self, beat, number, kind):
        """Rows for a scene; light scenes need dark letters."""
        key = ("scene", id(beat))
        if key in self.cache:
            return self.cache[key]
        k, a, style = self.k, self.accent, self.style
        lead = beat.get("lead") if kind == "stat" else ""
        big = beat["big"] if kind == "stat" else beat["title"]
        sub = "" if kind == "stat" else beat.get("sub", "")
        start, at = beat["start"] + 0.12, beat["key_at"] if kind == "stat" else beat["start"] + 0.2
        if kind != "stat" and style == "gold":
            words = timed(big, at, 0.12)
            rows = self.compose(words[:-2], words[-2:], timed(sub, at + 0.5, 0.08), number)
        else:
            rows = self.compose(timed(lead, start, 0.08), timed(big, at, 0.14), timed(sub, at + 0.5, 0.08), number)
        if style == "store":
            blue, grey = mix(a, (0, 120, 220), 0.3), (70, 72, 78)
            for row in rows:
                look = row.look
                color = blue if look.font == "tech" else ((224, 30, 30) if look.font == "script" else grey)
                row.look = Look(look.font, look.size, look.weight, color, None, None, 0.12, look.sx, look.sy,
                                look.upper, look.lead, look.track)
        elif style == "sale" and kind == "stat":
            for row in rows:
                if row.look.font == "wide" and row.look.weight >= 900:
                    row.look = Look("wide", row.look.size, 800, (255, 98, 18), shadow=0.3, sx=1.05, upper=None, lead=1.0)
        if kind == "stat" and style in ("sale", "store", "gold"):
            for row in rows:
                row.size *= 1.25 if row.look.size < 50 * k else 1.55
        self.cache[key] = rows
        return rows

    def video_card(self, source, w, h, focus):
        """Rounded tile that shows a piece of the footage itself."""
        w, h = int(w), int(h)
        crop_h = min(self.h, int(self.w * h / w))
        top = int(min(max(0, focus * self.h - crop_h / 2), self.h - crop_h))
        image = Image.fromarray(source[top:top + crop_h]).resize((w, h), Image.BILINEAR).convert("RGBA")
        key = ("mask", w, h)
        if key not in self.cache:
            self.cache[key] = round_mask(w, h, int(34 * self.u))
        image.putalpha(self.cache[key])
        return Sprite(image)

    def draw_scene(self, frame, beat, t, number):
        """Full-screen card for a number ("stat") or an idea with an icon ("window")."""
        style, u, w, h = self.style, self.u, self.w, self.h
        kind, local = beat["type"], t - beat["start"]
        rows = self.scene_rows(beat, number, kind)
        pop = overshoot(local / 0.4)
        if style == "gold":
            card = self.backdrop("gold").copy()
            self.rays(card, w * 0.2, h * 0.47, t, ease(local / 0.5))
            self.block(card, rows, w * 0.56, h * 0.53, t, limit=0.74)
        elif style == "studio" and kind == "stat":
            card = self.backdrop("yellow").copy()
            digits = "".join(ch for ch in beat["big"] if ch.isdigit() or ch in ".,%$")[:4].strip(".,")
            if digits:
                value = int(digits) if digits.isdigit() else None
                p = ease((t - beat["key_at"] + 0.25) / 0.6)
                shown = str(max(1, round(value * p))) if value is not None and p < 1 else digits
                look = Look("sans", 1, 800, self.accent, mix(self.accent, WHITE, 0.5), shadow=0.2)
                size = min(760 * u, w * 0.98 / look.width(digits, 100) * 100)
                blit(card, row_sprite(shown, look, size), w * 0.55, h * 0.72 + (1 - pop) * 90 * u)
            self.cache.setdefault(("white", id(beat)), self._paint_light(rows))
            self.block(card, rows, w / 2, h * 0.1, t, anchor="top", tall=0.33)
        elif style == "studio":
            card = self.backdrop("night").copy()
            self.block(card, rows, w / 2, h * 0.11, t, anchor="top", tall=0.27)
            size = int(350 * u)
            for angle, dim in ((7, 0.5), (-4, 1.0)):
                plate = box_sprite(int(size * 1.15), int(size * 1.25), int(30 * u), (26, 26, 28, 255), (150, 150, 150, 255),
                                   2 * u, angle + (1 - ease(local / 0.5)) * 10 if local < 0.5 else angle)
                blit(card, plate, w / 2, h * 0.62 + (1 - pop) * 120 * u, dim)
            blit(card, tinted_icon(beat["icon"], int(size * 0.55), self.accent), w / 2, h * 0.62 + (1 - pop) * 120 * u)
            self.pixels(card, t, ((0.12, 0.42), (0.9, 0.8), (0.12, 0.84)), number)
        elif style == "glow":
            card = np.zeros_like(frame)
            rise = (1 - ease(local / 0.45)) * 70 * u
            tile_w, tile_h = w * 0.88, h * 0.27
            blit(card, self.video_card(frame, tile_w, tile_h, 0.34), w / 2, h * 0.21 - rise)
            blit(card, self.video_card(frame, tile_w, tile_h, 0.80), w / 2, h * 0.79 + rise)
            self.block(card, rows, w / 2, h * 0.5, t, tall=0.25)
        elif style == "sale" and kind == "stat":
            card = self.backdrop("stripes").copy()
            self.block(card, rows, w / 2, h * 0.42, t)
            blit(card, self.icon_tile(beat["icon"], int(150 * u), (255, 98, 18)), w / 2, h * 0.68, ease(local / 0.3), pop)
        elif style == "sale":
            card = self.backdrop("sky").copy()
            y = h * 0.24
            for i, text in enumerate(x for x in (beat["title"], beat.get("sub")) if x):
                p = ease((local - 0.15 - i * 0.18) / 0.3)
                size = 40 * u * min(1.0, 0.68 * w / max(1, LABEL_LOOKS["white"].width(text, 40 * u)))
                label = label_sprite(text, "white", int(size), (34, 34, 36, 255), int(30 * u), int(15 * u), 0)
                blit(card, label, w / 2 + (1 - p) * (80 if i else -80) * u, y, p)
                y += label.h + 12 * u
            blit(card, self.icon_tile(beat["icon"], int(330 * u), (255, 120, 40)), w / 2, h * 0.62 + (1 - pop) * 160 * u)
        elif kind == "stat":
            card = self.backdrop("grid_star").copy()
            self.block(card, rows, w / 2, h * 0.47, t)
        else:
            card = self.backdrop("grid").copy()
            tile = self.icon_tile(beat["icon"], int(430 * u), mix(self.accent, (30, 130, 255), 0.5))
            blit(card, tile, w / 2, h * 0.47, ease(local / 0.2), 0.8 + 0.2 * pop)
            self.block(card, rows, w / 2, h * 0.47 + 235 * u, t, anchor="top", tall=0.2)
        return self.enter(frame, card, beat, t)

    def _paint_light(self, rows):
        """Yellow letters would vanish on the yellow scene."""
        for row in rows:
            look = row.look
            if look.color != INK:
                row.look = Look(look.font, look.size, look.weight, (255, 250, 214), WHITE, None, 0.3,
                                look.sx, look.sy, look.upper, look.lead, look.track)
        return True

    # --- blocks over the footage ----------------------------------------

    def spot_y(self, spot):
        if self.style == "studio" and self.stage:
            head = spot["head"] * self.stage[0]
            return min(0.8 * self.h, self.stage_top() + head * 1.3 + 0.13 * self.h)
        return spot["chest"] + 0.02 * self.h

    def chin(self, spot):
        return min(0.72 * self.h, max(spot["top"] + spot["head"] * 1.35, self.spot_y(spot) - 0.05 * self.h))

    def title(self, frame, beat, t, spot, clean, number):
        key = ("title", id(beat))
        if key not in self.cache:
            start = beat["start"] + 0.05
            lead = timed(beat["lead"], start, 0.12)
            words = timed(beat["big"], beat["key_at"], 0.16)
            self.cache[key] = (self.compose([], words, [], 0) if self.style == "poster" else
                               self.compose(lead, words, [], number), [Row(lead, self.looks["small"])])
        rows, lead_rows = self.cache[key]
        opacity = min(1.0, max(0.0, (beat["end"] - t) / 0.14))
        behind = beat["type"] == "hero" and spot["behind"] and self.style in ("poster", "studio", "glow")
        if self.style == "studio":
            return self.above(frame, rows, t, opacity)
        if self.style != "poster":
            return self.block(frame, rows, self.w / 2, self.spot_y(spot), t, opacity, top=self.chin(spot))
        if behind:
            keep = self.speaker.background(clean, beat.get("fresh", True))
            beat["fresh"] = False
            self.block(frame, rows, self.w / 2, spot["top"] + 0.035 * self.h, t, opacity, 0.92, keep,
                       "bottom" if len(rows) > 1 else "middle", tall=0.3)
        else:
            self.block(frame, rows, self.w / 2, self.spot_y(spot) + 0.02 * self.h, t, opacity, 0.84,
                       top=self.chin(spot) + 0.025 * self.h)
        if lead_rows[0].words:
            if behind:
                self.aside(frame, lead_rows, t, spot, opacity)
            else:
                self.block(frame, lead_rows, self.w / 2, self.chin(spot) + 0.02 * self.h, t, opacity, anchor="bottom")

    def aside(self, frame, rows, t, spot, opacity=1.0):
        """Small words next to the neck, where the frame is usually empty."""
        x = spot["center"] + spot["head"] * 0.62
        room = self.w * 0.96 - x
        if room < self.w * 0.2:
            return self.block(frame, rows, self.w / 2, self.spot_y(spot), t, opacity)
        for row in rows:
            row.align = "left"
        self.block(frame, rows, x, spot["top"] + spot["head"] * 1.15, t, opacity, room / self.w, anchor="top")

    def caption(self, frame, t):
        for number, item in enumerate(self.phrases):
            if not item["start"] <= t < item["end"] or not item["rows"]:
                continue
            spot = self.place(("caption", int(item["start"] / 2)), frame)
            opacity = min(1.0, max(0.0, (item["end"] - t) / 0.08))
            if self.style == "studio":
                self.above(frame, item["rows"], t, opacity)
            elif self.style == "poster" and len(item["rows"]) == 1:
                self.aside(frame, item["rows"], t, spot, opacity)
            else:
                self.block(frame, item["rows"], self.w / 2, self.spot_y(spot), t, opacity, top=self.chin(spot))
            return

    def pill(self, frame, beat, t, spot, number):
        u, k, w = self.u, self.k, self.w
        local = t - beat["start"]
        opacity = min(1.0, max(0.0, (beat["end"] - t) / 0.15))
        cx, cy = w / 2, self.spot_y(spot) + 0.03 * self.h
        key, at = ("pill", id(beat)), beat["start"] + 0.08
        style, looks = self.style, self.looks
        pop = 0.75 + 0.25 * overshoot(local / 0.32)
        if key not in self.cache:
            title, sub = timed(beat["title"], at, 0.1), timed(beat["sub"], at + 0.45, 0.07)
            if style == "gold":
                half = (len(title) + 1) // 2
                accent = Look("italic", 42 * k, 800, looks["alt"].color, upper=False, lead=1.02)
                plain = Look("italic", 42 * k, 800, WHITE, upper=False, lead=1.02)
                rows = [Row(title[:half], accent, align="left"), Row(title[half:], plain, align="left")]
            elif style == "sale":
                rows = [Row(title, looks["post"]), Row(sub, looks["small"])]
                framed = Row([("|", at), *title, ("|", at)], looks["post"])
                if framed.width() <= 0.86 * w:
                    rows[0] = framed
            elif style == "store":
                rows = [Row(title, looks["big"]), Row(sub, looks["small"])]
                rows[0].size *= 0.68
            else:
                rows = [Row(title, Look("sans", 42 * k, 700, WHITE, shadow=0.4, lead=1.05, track=-0.03))]
            self.cache[key] = [r for r in rows if r.words]
        rows = self.cache[key]
        if style == "poster":
            return self.labels(frame, beat["title"], beat["sub"], cx, cy, local, opacity, (38, 76, 232, 255), (196, 16, 16, 255))
        if style == "sale":
            self.block(frame, rows, cx, cy, t, opacity)
            return
        if style == "store":
            cy = max(cy, self.chin(spot) + 160 * u)
            tile = self.icon_tile(beat["icon"], int(120 * u), mix(self.accent, (30, 130, 255), 0.5))
            blit(frame, tile, cx, cy - 92 * u, opacity * ease(local / 0.2), pop)
            self.block(frame, rows, cx, cy - 18 * u, t, opacity, anchor="top")
            return
        if style == "gold":
            size, text_w = int(130 * u), 0.56 * w
            shown = ease(local / 0.25) * opacity
            self.pixels(frame, t, ((0.36, 0.0 + cy / self.h), (0.7, cy / self.h + 0.02)), number, 0.45 * shown)
            left = cx - (size + 24 * u + text_w) / 2
            x = left + size / 2
            edge = (*mix(self.accent, (255, 110, 0), 0.45), 255)
            blit(frame, box_sprite(size, size, 0, (190, 190, 190, 120), edge, 4 * u), x, cy, shown, pop)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    blit(frame, box_sprite(int(13 * u), int(13 * u), 0, edge), x + sx * size / 2 * pop,
                         cy + sy * size / 2 * pop, shown)
            blit(frame, tinted_icon(beat["icon"], int(size * 0.58), mix(self.accent, WHITE, 0.1)), x, cy, shown, pop)
            self.block(frame, rows, left + size + 24 * u, cy, t, opacity, text_w / w)
            if beat["sub"] and local > 0.4:
                self.gold_pill(frame, beat["sub"], cx, cy + size / 2 + 62 * u, ease((local - 0.4) / 0.25) * opacity)
            return
        # glow and studio: a glass plate with the text and a dark inner label
        size = int(84 * u)
        text_w = min(0.72 * w, max(rows[0].width(), 260 * u))
        lines = max(1, math.ceil(rows[0].width() / (0.72 * w)))
        sub = beat["sub"]
        box_w, box_h = text_w + 70 * u, (lines * 46 + (74 if sub else 0) + 54) * u
        shown = ease(local / 0.2) * opacity
        cy = max(cy, self.chin(spot) + size * 0.85 + box_h / 2)
        if style == "studio":
            plate = box_sprite(int(box_w), int(box_h), int(24 * u), (30, 30, 34, 238), (*self.accent, 220), 2.5 * u)
            blit(frame, plate, cx, cy, shown, pop)
        else:
            base.panel(frame, cx, cy, box_w * pop, box_h * pop, 26 * u, (120, 120, 126), u, shown, 0.35, 0.12)
        blit(frame, tinted_icon(beat["icon"], size, self.accent), cx, cy - box_h / 2 - size * 0.32, shown, pop)
        self.block(frame, rows, cx, cy - (30 * u if sub else 0) + 6 * u, t, opacity, 0.72)
        if sub and local > 0.35:
            label = label_sprite(sub.upper(), "tall", int(30 * u), (20, 20, 24, 210), int(22 * u), int(10 * u), 0)
            blit(frame, label, cx, cy + box_h / 2 - 44 * u, ease((local - 0.35) / 0.25) * opacity,
                 min(1.0, 0.84 * w / label.w))

    def gold_pill(self, frame, text, cx, cy, opacity):
        u = self.u
        label = label_sprite(text, "italic", int(33 * u), (226, 224, 226, 255), int(26 * u), int(20 * u), 0)
        scale = min(1.0, 0.8 * self.w / label.w)
        ring = box_sprite(int(label.w * scale + 22 * u), int(label.h * scale + 22 * u), int(44 * u), (0, 0, 0, 0),
                          (*self.accent, 255), 2 * u)
        blit(frame, ring, cx, cy, opacity)
        blit(frame, label, cx, cy, opacity, scale)

    def labels(self, frame, first, second, cx, cy, local, opacity, color1, color2):
        """Two tilted labels that overlap slightly."""
        u = self.u
        for i, (text, fill, angle) in enumerate(((first, color1, 3), (second, color2, -3))):
            p = (local - 0.08 - i * 0.35) / 0.3
            if not text or p <= 0:
                continue
            label = label_sprite(text.upper() if i == 0 else text, "tall", int((46 if i == 0 else 42) * u), fill,
                                 int(26 * u), int(13 * u), angle)
            fit = min(1.0, 0.86 * self.w / label.w)
            blit(frame, label, cx + (18 if i == 0 else -12) * u, cy + i * 84 * u, opacity * ease(p),
                 fit * (0.6 + 0.4 * overshoot(p)))

    def cta(self, frame, beat, t, spot, number):
        u, w = self.u, self.w
        key, local = ("cta", id(beat)), t - beat["start"]
        contact = beat.get("contact") or (beat["big"] if beat.get("plain") else "")
        if key not in self.cache:
            at = beat["start"] + 0.1
            big = "" if beat.get("plain") else beat["big"].strip("“”\"«»")
            lead = timed(beat["lead"], at, 0.1)
            if not big:
                words = lead
                self.cache[key] = self.compose([], words[:1], words[1:], 0)
            else:
                self.cache[key] = self.compose(lead, timed(big, at + 0.1 * len(lead) + 0.1, 0.15), [], 0)
        rows = self.cache[key]
        if self.style == "studio":
            self.above(frame, rows, t)
            y = (0.94 if self.close_up() else 0.82) * self.h
        else:
            cy = self.spot_y(spot)
            top = self.chin(spot)
            total = self.block(frame, rows, w / 2, cy, t, tall=0.24, top=top)
            y = min(0.9 * self.h, max(top, cy - total / 2) + total + 62 * u)
        if not contact:
            return
        p = (local - 0.7) / 0.35
        if p <= 0:
            return
        if self.style == "poster":
            label = label_sprite(contact, "tall", int(50 * u), (14, 138, 20, 255), int(34 * u), int(16 * u), -3)
            blit(frame, label, w / 2, y + 14 * u, ease(p), min(1, 0.84 * w / label.w) * (0.6 + 0.4 * overshoot(p)))
        elif self.style == "gold":
            self.gold_pill(frame, contact, w / 2, y, ease(p))
        else:
            # The contact is typed into a white field.
            look = LABEL_LOOKS["ink"]
            size = 36 * u * min(1.0, 0.62 * w / max(1, look.width(contact, 36 * u)))
            field_w, field_h = look.width(contact, size) + 130 * u, 76 * u
            blit(frame, box_sprite(int(field_w), int(field_h), int(26 * u), (255, 255, 255, 255)), w / 2, y,
                 ease(p), 0.8 + 0.2 * overshoot(p))
            badge_key = ("badge", int(44 * u))
            if badge_key not in self.cache:
                self.cache[badge_key] = Sprite(_round_icon((37, 190, 90, 255), int(44 * u)))
            left = w / 2 - field_w / 2
            blit(frame, self.cache[badge_key], left + 46 * u, y, ease(p))
            shown = contact[:int(max(0, local - 0.95) / 0.05)]
            if shown:
                sprite = row_sprite(shown, Look("wide", size, 800, INK, shadow=0.0, sx=1.08), size)
                blit(frame, sprite, left + 82 * u + (sprite.w - 2 * sprite.pad) / 2, y)

    # --- footage --------------------------------------------------------

    def close_up(self):
        return self.stage is not None and self.stage[1] < 0.04 * self.h

    def above(self, frame, rows, t, opacity=1.0):
        """Text over the head, or on a light strip below when there is no room."""
        if self.close_up():
            return self.block(frame, rows, self.w / 2, 0.78 * self.h, t, opacity, tall=0.28)
        return self.block(frame, rows, self.w / 2, self.stage_top() - 0.02 * self.h, t, opacity,
                          anchor="bottom", tall=0.34)

    def stage_top(self):
        """Upper edge of the speaker on the light stage."""
        if self.stage is None:
            return 0.42 * self.h
        scale, top, shift = self.stage
        return max(0.24 * self.h, self.h - (self.h - top) * scale + shift)

    def put_on_stage(self, frame, t):
        """Cut the speaker out and place them on a clean light background."""
        light = self.backdrop("stage")
        mask = None if self.speaker.net is None else self.speaker.background(frame, self.stage is None)
        presence = 0.0 if mask is None else 1 - float(mask[::16, ::16].mean())
        if presence < 0.05:
            # Nobody in the frame: keep the footage, lighten the part under the text.
            k = np.clip(1.25 - np.arange(self.h, dtype=np.float32) / (0.42 * self.h), 0, 0.92)[:, None, None]
            return (frame * (1 - k) + light * k).astype(np.uint8)
        body = np.clip((1 - mask - 0.3) / 0.6, 0, 1)
        if self.stage is None:
            self.speaker.locate(frame)
            top = self.speaker.top if self.speaker.known else 0.3 * self.h
            edge = max(2, self.w // 50)
            cropped = max(body[:, :edge].mean(), body[:, -edge:].mean()) > 0.03
            if top < 0.04 * self.h:
                self.stage = (1.0, top, 0)  # the head itself is cropped: leave it there
            elif cropped:
                # Shoulders leave the frame: move the speaker down, or the cut would show.
                self.stage = (1.0, top, max(0, int(0.37 * self.h - top)))
            else:
                self.stage = (min(1.0, max(0.70, 0.60 * self.h / max(1.0, self.h - top))), top, 0)
        scale, _, shift = self.stage
        alpha = refine(frame, body)
        person = frame
        if scale < 0.99:
            size = (int(self.w * scale), int(self.h * scale))
            person = np.asarray(Image.fromarray(frame).resize(size, Image.BILINEAR))
            alpha = alpha.resize(size, Image.BILINEAR)
        else:
            alpha = alpha.resize((self.w, self.h), Image.BILINEAR)
        sw, sh = alpha.size
        x, y = (self.w - sw) // 2, self.h - sh + shift
        # Soft shadow behind, then the person.
        shadow = alpha.resize((sw // 16, sh // 16)).filter(ImageFilter.GaussianBlur(2)).resize((sw, sh), Image.BILINEAR)
        out = Image.fromarray(light)
        out.paste((120, 122, 140), (x, y), shadow.point(lambda v: int(v * 0.3)))
        out.paste(Image.fromarray(person), (x, y), alpha)
        result = np.asarray(out).copy()
        if self.close_up():
            k = np.clip((np.arange(self.h, dtype=np.float32) / self.h - 0.5) / 0.2, 0, 0.94)[:, None, None]
            result = (result * (1 - k) + light * k).astype(np.uint8)
        return result

    def zoomed(self, frame, active):
        """Jump-cut zoom on strong phrases, anchored to the top to keep the headroom."""
        if self.style in ("studio", "store") or not any(b["type"] == "punch" for _, b in active):
            return frame
        factor = 1.14
        cw, ch = int(self.w / factor), int(self.h / factor)
        x = int(min(max(0, self.speaker.center - cw / 2), self.w - cw))
        y = int((self.h - ch) * 0.25)
        return np.asarray(Image.fromarray(frame[y:y + ch, x:x + cw]).resize((self.w, self.h), Image.BILINEAR)).copy()

    def draw(self, frame, t):
        active = [(i, b) for i, b in enumerate(self.beats) if b["start"] <= t < b["end"]]
        raw = any(a <= t < b for a, b in self.raw_spans)
        source = frame
        if self.style == "studio":
            if not raw and not any(b["type"] in ("stat", "window") and 0.22 < t - b["start"] < b["end"] - b["start"] - 0.22
                                   for _, b in active):
                frame = self.put_on_stage(frame, t)
                self.pixels(frame, t, ((0.1, 0.1), (0.9, 0.13), (0.07, 0.45), (0.93, 0.38)), 5, 0.6)
        else:
            frame = self.zoomed(frame, active)
            if self.style == "sale" and active and active[0][0] == 0 and t < 3 and not raw:
                grey = frame @ np.float32((0.3, 0.59, 0.11))
                frame = np.repeat(grey[..., None], 3, axis=2).astype(np.uint8)
            source = frame
            frame = ((frame.astype(np.uint16) * self.shade) >> 8).astype(np.uint8)
        for number, beat in active:
            kind = beat["type"]
            if kind in ("stat", "window") and self.style != "poster":
                return self.draw_scene(frame, beat, t, number)
            spot = self.place(number, source)
            if kind in ("stat", "window"):
                frame = self.flash(frame, t - beat["start"], (255, 96, 20))
                if kind == "window":
                    self.pill(frame, beat, t, spot, number)
                    continue
            if kind in ("hero", "punch", "stat"):
                self.title(frame, beat, t, spot, source, number)
            elif kind == "cta":
                if self.style in ("poster", "glow"):
                    frame = self.flash(frame, t - beat["start"], (255, 170, 90), 0.35)
                self.cta(frame, beat, t, spot, number)
            else:
                self.pill(frame, beat, t, spot, number)
        if not active:
            self.caption(frame, t)
        return frame


def refine(frame, alpha, radius=3, eps=6e-4):
    """Guided filter at a quarter of the size: pulls the coarse mask onto real edges."""
    h, w = alpha.shape
    size = (w // 4, h // 4)
    guide = np.asarray(Image.fromarray(frame).convert("L").resize(size, Image.BOX), np.float32) / 255
    mask = np.asarray(Image.fromarray(alpha.astype(np.float32)).resize(size, Image.BILINEAR), np.float32)

    def mean(data):
        for axis in (0, 1):
            data = np.pad(data, [(radius + 1, radius) if i == axis else (0, 0) for i in (0, 1)], mode="edge")
            total = np.cumsum(data, axis=axis, dtype=np.float64)
            n = data.shape[axis]
            step = 2 * radius + 1
            data = ((np.take(total, range(step, n), axis) - np.take(total, range(0, n - step), axis)) / step
                    ).astype(np.float32)
        return data

    mg, mm = mean(guide), mean(mask)
    a = (mean(guide * mask) - mg * mm) / (mean(guide * guide) - mg * mg + eps)
    b = mm - a * mg
    fine = np.asarray(Image.fromarray(frame).convert("L").resize((w // 2, h // 2), Image.BILINEAR), np.float32) / 255
    a, b = (np.asarray(Image.fromarray(mean(x)).resize((w // 2, h // 2), Image.BILINEAR)) for x in (a, b))
    return Image.fromarray((np.clip((a * fine + b - 0.15) / 0.7, 0, 1) * 255).astype(np.uint8))


def clear_caches():
    _LOOKS_BY_ID.clear()
    for cached in (_row_sprite, _soft_row, box_sprite, label_sprite, tinted_icon):
        cached.cache_clear()
