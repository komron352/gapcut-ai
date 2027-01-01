"""OSONI "reels" edit styles: glass, gift, present, market, app, marker, cream, paper and fresh.

Each one is a complete edit: captions with their own text animation, full-screen scenes,
cards, transitions and a sound for every text that appears (see sound_cues).
The planning, the speaker mask and the drawing tools come from neon_style.py and studio_style.py.
"""

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import neon_style as base
import studio_style as studio
from neon_style import Sprite, blit, ease, motion_blur, overshoot
from studio_style import INK, WHITE, Look, Row, box_sprite, mix, round_mask, timed, tinted_icon, vertical

STYLES = ("glass", "gift", "present", "market", "app", "marker", "cream", "paper", "fresh")
# Every n-th caption gets a big key word.
studio.RATES.update(glass=2, gift=2, present=1, market=3, app=1, marker=3, cream=3, paper=2, fresh=2)
# Between the footage and a full-screen scene.
MOVES = {"glass": "blur", "gift": "blur", "present": "slide", "market": "flash", "app": "rise",
         "marker": "whip", "cream": "flash", "paper": "rise", "fresh": "whip"}
CREAM = (244, 240, 176)


# =========================================================
# SOUND: every text that appears is heard
# =========================================================

REVEAL_SOUND = {"rise": "pop", "pop": "pop", "blur": "whoosh", "letters": "rattle", "type": "type",
                "flash": "shine", "wipe": "swish"}
# scene: a full-screen card comes in; big: the key word; small: ordinary captions
SOUNDS = {
    "glass": ("whoosh", "shine", "tick"), "gift": ("whoosh", "ding", "tick"),
    "present": ("swish", "swish", "tick"), "market": ("hit", "shine", "tick"),
    "app": ("whoosh", "swish", "pop"), "marker": ("whoosh", "swish", "tick"),
    "cream": ("impact", "whoosh", "tick"), "paper": ("swish", "type", "tick"),
    "fresh": ("whoosh", "whoosh", "click"),
    # the earlier styles
    "gold": ("whoosh", "whoosh", "tick"), "studio": ("whoosh", "hit", "tick"), "glow": ("whoosh", "shine", "tick"),
    "poster": ("impact", "hit", "tick"), "sale": ("whoosh", "ding", "tick"), "store": ("whoosh", "swish", "tick"),
}


def sound_cues(words, beats, style, reveal=None, captions=True):
    """(time, sound, strength) for scenes, cards and captions, strongest first when they collide."""
    scene, big, small = SOUNDS.get(style, SOUNDS["glass"])
    if reveal:
        big = REVEAL_SOUND.get(reveal, big)
    found = []  # (priority, time, sound, strength)
    for beat in beats:
        start, kind = beat["start"], beat["type"]
        if kind in ("stat", "window"):
            found.append((0, max(0.0, start - 0.05), scene, 1.0))
            at = beat["key_at"] if kind == "stat" else start + 0.45
            found.append((1, at, "impact" if kind == "stat" else big, 0.9))
        elif kind in ("hero", "punch"):
            found.append((1, beat["key_at"], big, 0.9))
        elif kind == "cta":
            found += [(0, start, "whoosh", 1.0), (1, start + 0.95, "type" if beat.get("contact") or beat.get("plain") else "pop", 0.8),
                      (2, start + 1.7, "ding", 0.7)]
        else:
            found.append((1, start, "pop", 0.9))
    if captions:
        for number, item in enumerate(studio.phrase_groups(words, beats)):
            part = item["words"]
            if number % studio.RATES.get(style, 2) == 0 and len(part) > 1:
                key, _ = base._key_range(part, 0, len(part) - 1, 14)
                found.append((2, part[key]["start"] - 0.04, big, 0.75))
            else:
                found.append((3, item["start"], small, 0.7))
    chosen = []
    limit = max(48, int((words[-1]["end"] if words else 0) * 1.2))  # enough for the whole video
    for _, moment, sound, strength in sorted(found, key=lambda x: x[:2]):
        if moment > -0.1 and all(abs(moment - other[0]) >= 0.28 for other in chosen):
            chosen.append((max(0.0, moment), sound, strength))
    return sorted(chosen[:limit])


# =========================================================
# COMPOSITOR
# =========================================================

class Reels(studio.Studio):
    def __init__(self, *args, length=0.0, **extra):
        super().__init__(*args, **extra)
        self.length = length or (self.words[-1]["end"] + 0.5 if self.words else 1.0)

    # --- style tables ---------------------------------------------------

    def _looks(self):
        k, a = self.k, self.accent
        deep = mix(a, (0, 0, 0), 0.45)
        table = {
            # A quiet line, then a strong white word; gold italic appears in the scenes.
            "glass": (Look("sans", 34 * k, 500, WHITE, shadow=0.7, lead=1.1, track=-0.02, reveal="rise"),
                      Look("sans", 66 * k, 800, WHITE, shadow=0.55, upper=True, lead=1.02, track=-0.03, reveal="rise"),
                      Look("serif", 64 * k, 600, a, mix(a, WHITE, 0.45), shadow=0.5, lead=1.0, reveal="blur")),
            "gift": (Look("sans", 33 * k, 500, WHITE, shadow=0.75, lead=1.08, track=-0.02, reveal="rise"),
                     Look("sans", 60 * k, 800, WHITE, shadow=0.65, lead=1.0, track=-0.03, reveal="rise"),
                     Look("serif", 66 * k, 700, a, mix(a, WHITE, 0.5), shadow=0.5, lead=1.0, reveal="pop")),
            # Key words stand on a coloured plate that is drawn from left to right.
            "present": (Look("wide", 30 * k, 700, WHITE, shadow=0.8, lead=1.22, reveal="rise"),
                        Look("wide", 50 * k, 900, WHITE, shadow=0.0, upper=True, lead=1.24, box=a, reveal="rise"),
                        Look("tall", 104 * k, 700, WHITE, shadow=0.12, upper=True, lead=1.12, reveal="letters")),
            "app": (Look("wide", 30 * k, 700, WHITE, shadow=0.8, lead=1.22, reveal="rise"),
                    Look("wide", 50 * k, 900, WHITE, shadow=0.0, upper=True, lead=1.24, box=mix(a, (0, 0, 0), 0.1), reveal="wipe"),
                    Look("wide", 60 * k, 900, INK, shadow=0.0, upper=True, lead=1.1, reveal="pop")),
            "market": (Look("sans", 34 * k, 600, WHITE, shadow=0.75, lead=1.12, track=-0.02, reveal="rise"),
                       Look("tall", 92 * k, 700, mix(a, WHITE, 0.5), mix(a, (200, 70, 0), 0.45), shadow=0.45, sy=1.28,
                            upper=True, lead=0.98, grad="v", reveal="flash"),
                       Look("tall", 92 * k, 700, WHITE, (205, 205, 205), shadow=0.45, sy=1.28, upper=True, lead=0.98,
                            grad="v", reveal="flash")),
            "marker": (Look("wide", 32 * k, 700, WHITE, shadow=0.75, lead=1.12, reveal="rise"),
                       Look("tall", 82 * k, 700, WHITE, shadow=0.5, sy=1.2, upper=True, lead=1.02, reveal="blur"),
                       Look("tall", 80 * k, 700, INK, shadow=0.0, sy=1.15, upper=True, lead=1.14, box=a, reveal="wipe")),
            # Tight condensed capitals next to a wide italic.
            "cream": (Look("wide", 36 * k, 700, WHITE, shadow=0.7, lead=1.08, track=-0.05, reveal="blur"),
                      Look("tall", 100 * k, 700, mix(a, WHITE, 0.25), shadow=0.45, sx=0.94, sy=1.3, upper=True, lead=0.94,
                           track=-0.03, reveal="flash"),
                      Look("serif", 76 * k, 500, mix(a, WHITE, 0.25), shadow=0.45, upper=True, lead=0.86, track=-0.05, reveal="blur")),
            "paper": (Look("italic", 36 * k, 600, WHITE, shadow=0.75, lead=1.12, reveal="rise"),
                      Look("wide", 62 * k, 900, WHITE, shadow=0.1, lead=1.18, box=a, reveal="type"),
                      Look("serif", 80 * k, 700, (255, 226, 130), (214, 150, 40), shadow=0.7, upper=True, lead=1.0,
                           grad="v", reveal="wipe")),
            "fresh": (Look("sans", 38 * k, 800, INK, shadow=0.0, lead=1.24, track=-0.02, box=(246, 246, 245), reveal="wipe"),
                      Look("sans", 78 * k, 900, deep, a, shadow=0.0, lead=1.2, track=-0.04, grad="h",
                           box=(246, 246, 245), reveal="blur"),
                      Look("sans", 78 * k, 900, WHITE, shadow=0.0, lead=1.2, track=-0.04, box=a, reveal="blur")),
        }[self.style]
        small, big, alt = table
        return {"small": small, "big": big, "alt": alt, "post": small}

    def _shade(self):
        y, x = np.mgrid[0:self.h, 0:self.w].astype(np.float32)
        y, x = y / self.h, x / self.w
        down = np.clip((y - 0.42) / 0.58, 0, 1)
        edge = np.clip(np.hypot((x - 0.5) * 1.15, y - 0.5) * 1.5 - 0.45, 0, 1)
        level = {
            "glass": 0.97 - 0.34 * down, "gift": 0.97 - 0.45 * down ** 1.2, "market": 1.0 - 0.80 * down ** 1.5,
            "marker": 0.90 - 0.34 * edge, "cream": 0.80 - 0.40 * edge, "paper": 1.0 - 0.34 * down,
        }.get(self.style, np.ones_like(x))
        return (np.clip(level, 0.15, 1) * 256).astype(np.uint16)[..., None]

    def compose(self, before, big, after, variant=0):
        looks, style, k = self.looks, self.style, self.k
        words = [p for p in big if p[0]]
        half = max(1, len(words) // 2)
        rows = [Row(before, looks["small"])]
        if style == "cream":
            rows += ([Row(words[:half], looks["big"]), Row(words[half:], looks["alt"], 26 * k)] if len(words) > 1
                     else [Row(words, looks["alt" if variant % 2 else "big"])])
        elif style == "market":
            rows.append(Row(words, looks["alt" if variant % 3 == 2 else "big"]))
        elif style in ("marker", "fresh"):
            rows.append(Row(words, looks["alt" if variant % 2 else "big"]))
        else:
            rows.append(Row(words, looks["big"]))
        rows.append(Row(after, looks["post"]))
        return [r for r in rows if r.words]

    # --- small tools ----------------------------------------------------

    def focus(self, frame, number):
        """Height of the face, as a share of the frame."""
        spot = self.place(("scene", number), frame)
        return min(0.75, (spot["top"] + spot["head"] * 0.95) / self.h)

    def picture(self, source, w, h, focus, radius):
        """Rounded tile with a piece of the footage; the size may change every frame."""
        w, h = max(8, int(w)), max(8, int(h))
        ratio = min(self.h / h, self.w / w)
        cw, ch = int(w * ratio), int(h * ratio)
        top = int(min(max(0, focus * self.h - ch / 2), self.h - ch))
        left = (self.w - cw) // 2
        image = Image.fromarray(source[top:top + ch, left:left + cw]).resize((w, h), Image.BILINEAR).convert("RGBA")
        image.putalpha(round_mask(w, h, int(radius)))
        return Sprite(image)

    def corner(self, frame, color, cx, cy, size, power):
        """Soft coloured light."""
        key = ("light", cx, cy, size)
        if key not in self.cache:
            y, x = np.mgrid[0:self.h // 8 + 1, 0:self.w // 8 + 1].astype(np.float32)
            d = np.hypot(x * 8 / self.w - cx, (y * 8 / self.h - cy) * self.h / self.w) / size
            mask = Image.fromarray((np.exp(-d * d * 2) * 255).astype(np.uint8)).resize((self.w, self.h), Image.BILINEAR)
            self.cache[key] = np.asarray(mask, np.float32)[..., None] / 255
        mask = self.cache[key] * power
        return (frame + (np.float32(color) - frame) * mask).astype(np.uint8)

    def dust(self, frame, t, count, color, seed=4, size=5, speed=26):
        rng = random.Random(seed)
        u = self.u
        for _ in range(count):
            x0, y0, r, v = rng.random(), rng.random(), rng.uniform(0.4, 1) * size * u, rng.uniform(0.5, 1.4) * speed * u
            y = (y0 * self.h + v * t) % self.h
            x = x0 * self.w + math.sin(t * 0.8 + y0 * 9) * 14 * u
            dot = box_sprite(max(2, int(r * 2)), max(2, int(r * 2)), int(r), (*color, 255), blur=1)
            blit(frame, dot, x, y, 0.25 + 0.5 * rng.random())

    def enter(self, frame, card, beat, t):
        move, local, left = MOVES[self.style], t - beat["start"], beat["end"] - t
        if move == "flash":
            return self.flash(card, local, mix(self.accent, WHITE, 0.3), 0.3)
        if move == "slide":  # the scene itself moves the speaker into place
            return card
        span = 0.24 if move == "whip" else 0.3
        if local >= span and left >= span:
            return card
        p = ease(local / span) if local < span else ease(left / span)
        p = min(1.0, max(0.0, p))
        if move == "whip":
            old, new = (frame, card) if local < span else (card, frame)
            q = p if local < span else 1 - p
            shift = int(self.w * q)
            return motion_blur(np.concatenate([old[:, shift:], new[:, :shift]], axis=1), math.sin(math.pi * q))
        if move == "rise":
            edge = int(self.h * (1 - p))
            return np.concatenate([frame[:edge], card[:self.h - edge]], axis=0)
        mixed = (frame + (card.astype(np.float32) - frame) * p).astype(np.uint8)
        return self.soft(mixed, math.sin(math.pi * p))

    def soft(self, frame, power):
        """Out of focus; cheap, because it works on a reduced copy."""
        factor = 1 + int(power * 15)
        if factor < 2:
            return frame
        small = Image.fromarray(frame).resize((max(4, self.w // factor), max(4, self.h // factor)), Image.BOX)
        return np.asarray(small.filter(ImageFilter.GaussianBlur(1)).resize((self.w, self.h), Image.BICUBIC)).copy()

    # --- backgrounds ----------------------------------------------------

    def backdrop(self, name):
        if name in self.cache:
            return self.cache[name]
        w, h, u, a = self.w, self.h, self.u, self.accent
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        if name == "gift":
            image = vertical(w, h, (30, 62, 46), (12, 32, 23))
            noise = np.random.default_rng(3).normal(0, 2.2, (h, w, 1))
            image = np.clip(image + noise, 0, 255).astype(np.uint8)
        elif name == "present":
            image = vertical(w, h, (240, 246, 252), (214, 232, 248))
        elif name == "board":
            top, low = mix(a, WHITE, 0.10), mix(a, (0, 10, 50), 0.34)
            image = vertical(w, h, top, low).astype(np.float32)
            for shift in (0.0, 0.16):
                wave = h * (0.30 + shift) + np.sin(x / w * 4.2 + shift * 20) * h * 0.06
                image += (np.abs(y - wave) < 1.2 * u)[..., None] * 34.0
                image += (y > wave)[..., None] * 5.0
            image = np.clip(image, 0, 255).astype(np.uint8)
        elif name == "app":
            image = vertical(w, h, (206, 207, 212), (236, 234, 232))
        elif name == "marker":
            image = vertical(w, h, (40, 39, 44), (30, 29, 33))
            image = self.corner(image, mix(a, (70, 70, 20), 0.55), 0.85, 0.1, 0.5, 0.5)
            image = self.corner(image, mix(a, (70, 70, 20), 0.6), 0.1, 0.9, 0.55, 0.4)
        elif name == "paper":
            image = np.full((h, w, 3), 249, np.uint8)
            for cx, cy in ((0.0, 0.0), (1.0, 0.03), (0.02, 1.0), (1.0, 0.95)):
                image = self.corner(image, mix(a, WHITE, 0.1), cx, cy, 0.3, 0.85)
        else:  # fresh
            light = np.exp(-(((x / w - 0.5) / 0.7) ** 2 + ((y / h - 0.45) / 0.55) ** 2))[..., None]
            image = 205 + 38 * light
            step = int(64 * u)
            image = image + ((x % step < 1.5) | (y % step < 1.5))[..., None] * 7.0
            image = np.broadcast_to(np.clip(image, 0, 255), (h, w, 3)).astype(np.uint8).copy()
        self.cache[name] = image
        return image

    # --- full-screen scenes ---------------------------------------------

    def words_for(self, beat, big, *, lead=None, sub=None, step=0.12):
        """Rows of a scene: lead, main words, explanation, each in the given look."""
        key = ("words", id(beat))
        if key not in self.cache:
            stat = beat["type"] == "stat"
            start = beat["start"] + 0.18
            at = max(start, beat["key_at"]) if stat else start + 0.14
            main = timed(beat["big"] if stat else beat["title"], at, step)
            rows = [Row(timed(beat.get("lead") if stat else "", start, 0.08), lead or self.looks["small"]),
                    Row(main, big),
                    Row(timed("" if stat else beat.get("sub"), at + 0.5, 0.07), sub or lead or self.looks["small"])]
            self.cache[key] = [r for r in rows if r.words]
        return self.cache[key]

    def draw_scene(self, frame, beat, t, number):
        local = t - beat["start"]
        card = getattr(self, "scene_" + self.style)(frame, beat, t, local, number)
        return self.enter(frame, card, beat, t)

    def scene_glass(self, frame, beat, t, local, number):
        """Blurred room, a glass plate with the words, the speaker in a small window."""
        u, w, h, k = self.u, self.w, self.h, self.k
        card = (self.soft(frame, 0.9) * 0.42).astype(np.uint8)
        p = ease((local - 0.05) / 0.4)
        y = h * 0.31 + (1 - p) * 40 * u
        base.panel(card, w / 2, y, w * 0.88, h * 0.35, 34 * u, (190, 176, 150), u, p, 0.22, 0.10)
        rows = self.words_for(beat, self.looks["alt"] if beat["type"] == "window" else
                              Look("sans", 104 * k, 800, WHITE, shadow=0.4, upper=True, lead=1.0, track=-0.04, reveal="rise"),
                              sub=Look("sans", 32 * k, 500, (226, 222, 214), lead=1.15, reveal="rise"))
        ring = int(104 * u)
        blit(card, box_sprite(ring, ring, ring // 2, (255, 255, 255, 34), (*mix(self.accent, WHITE, 0.3), 190), 2 * u),
             w / 2, y - h * 0.115, p, 0.7 + 0.3 * overshoot((local - 0.15) / 0.4))
        blit(card, tinted_icon(beat["icon"], int(54 * u), WHITE), w / 2, y - h * 0.115, p)
        self.block(card, rows, w / 2, y + h * 0.05, t, p, limit=0.78, tall=0.19)
        face = self.picture(frame, w * 0.88, h * 0.36, self.focus(frame, number), 34 * u)
        blit(card, box_sprite(int(w * 0.88) + int(6 * u), int(h * 0.36) + int(6 * u), int(36 * u), (255, 255, 255, 150)),
             w / 2, h * 0.70 + (1 - p) * 60 * u, p * 0.7)
        blit(card, face, w / 2, h * 0.70 + (1 - p) * 60 * u, p)
        return card

    def scene_gift(self, frame, beat, t, local, number):
        """Cream cards on dark green; the big one turns over."""
        u, w, h = self.u, self.w, self.h
        card = self.backdrop("gift").copy()
        self.dust(card, t, 34, (238, 226, 190), number)
        turn = min(1.0, max(0.0, (t - max(beat["key_at"], beat["start"] + 0.35) + 0.25) / 0.45))
        squeeze = abs(math.cos(math.pi * turn))
        m = min(w, h * 9 / 16)
        size = int(m * 0.62)
        cx, cy = w / 2, h * 0.37
        grow = 0.8 + 0.2 * overshoot(local / 0.4)
        for i, (dx, dy, angle) in enumerate(((-0.27, -0.05, 9), (0.27, 0.04, -8))):
            p = ease((local - 0.1 * i) / 0.4)
            blit(card, self.cream_card(int(size * 0.72), angle), cx + dx * m * p, cy + dy * h, 0.55 * p)
        key = ("gift", id(beat), turn < 0.5)
        if key not in self.cache:
            plate = self.cream_card(size, 0)
            art = Image.fromarray(np.dstack([plate.rgb, plate.a * 255]).astype(np.uint8), "RGBA")
            canvas = np.asarray(art.convert("RGB")).copy()
            digits = "".join(c for c in (beat.get("big") or "") if c.isdigit() or c in ".,%$+-").strip(".,")
            gold = mix(self.accent, (110, 62, 0), 0.5)
            if turn < 0.5:
                blit(canvas, tinted_icon("star", int(size * 0.34), gold), canvas.shape[1] / 2, canvas.shape[0] / 2)
            elif beat["type"] == "stat" and digits:
                look = Look("serif", 1, 700, gold, shadow=0.0)
                fit = min(size * 0.46, size * 0.78 / look.width(digits, 100) * 100)
                blit(canvas, studio.row_sprite(digits, look, fit), canvas.shape[1] / 2, canvas.shape[0] / 2)
            else:
                blit(canvas, tinted_icon(beat["icon"], int(size * 0.5), gold), canvas.shape[1] / 2, canvas.shape[0] / 2)
            self.cache[key] = Sprite(Image.fromarray(np.dstack([canvas, plate.a * 255]).astype(np.uint8), "RGBA"))
        plate = self.cache[key]
        if squeeze < 0.995:
            image = Image.fromarray(np.dstack([plate.rgb, plate.a * 255]).astype(np.uint8), "RGBA")
            plate = Sprite(image.resize((max(2, int(plate.w * squeeze)), plate.h), Image.BILINEAR))
        blit(card, plate, cx, cy, ease(local / 0.25), grow)
        self.block(card, self.words_for(beat, self.looks["alt"]), w / 2, h * 0.63, t, anchor="top", tall=0.26)
        return card

    def cream_card(self, size, angle):
        key = ("cream", size, angle)
        if key not in self.cache:
            gold = mix(self.accent, (150, 100, 30), 0.4)
            k = 2
            image = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
            pen = ImageDraw.Draw(image)
            pen.rounded_rectangle((0, 0, size * k - 1, size * k - 1), size * 0.035 * k, fill=(242, 233, 216, 255))
            pen.rounded_rectangle((size * 0.03 * k, size * 0.03 * k, size * 0.97 * k, size * 0.97 * k), size * 0.02 * k,
                                  outline=(*gold, 255), width=max(2, int(size * 0.006 * k)))
            for fx in (0.075, 0.925):
                for fy in (0.075, 0.925):
                    r = size * 0.012 * k
                    pen.ellipse((fx * size * k - r, fy * size * k - r, fx * size * k + r, fy * size * k + r), fill=(*gold, 255))
            if angle:
                image = image.rotate(angle, Image.BICUBIC, expand=True)
            self.cache[key] = Sprite(image.resize((image.width // k, image.height // k), Image.LANCZOS))
        return self.cache[key]

    def scene_present(self, frame, beat, t, local, number):
        """The speaker moves into the lower window, a board opens above."""
        u, w, h, k = self.u, self.w, self.h, self.k
        p = ease(min(local, beat["end"] - t) / 0.34)
        card = self.backdrop("present").copy()
        bw, bh = w * 0.90, h * 0.42
        box_w, box_h = w + (bw - w) * p, h + (bh - h) * p
        cy = h / 2 + (h * 0.735 - h / 2) * p
        focus = 0.5 + (self.focus(frame, number) + 0.02 - 0.5) * p
        blit(card, self.picture(frame, box_w, box_h, focus, 34 * u * p), w / 2, cy)
        board = self.backdrop("board")
        by = h * 0.265 - (1 - p) * h * 0.52
        key = ("board", int(bw), int(bh))
        if key not in self.cache:
            image = Image.fromarray(board).resize((int(bw), int(bh)), Image.BILINEAR).convert("RGBA")
            image.putalpha(round_mask(image.width, image.height, int(34 * u)))
            self.cache[key] = Sprite(image)
        blit(card, self.cache[key], w / 2, by)
        shift = by - h * 0.265
        script = Look("script", 62 * k, 600, WHITE, shadow=0.0, lead=0.9, reveal="wipe")
        big = self.looks["alt"] if beat["type"] == "stat" else Look(
            "tall", 78 * k, 700, WHITE, shadow=0.12, upper=True, lead=1.1, reveal="letters")
        rows = self.words_for(beat, big, lead=script, sub=Look("wide", 27 * k, 600, WHITE, shadow=0, lead=1.2, reveal="rise"))
        self.block(card, rows, w / 2, h * 0.195 + shift, t, limit=0.84, tall=0.23)
        q = ease((local - 0.45) / 0.35)
        if q > 0.02:
            self.facts(card, beat, w / 2, h * 0.395 + shift, w * 0.78, h * 0.105, q, t)
        return card

    def facts(self, card, beat, cx, cy, width, height, q, t):
        """White strip: a real percentage as a bar, otherwise the topic as an icon with a running line."""
        u, a = self.u, self.accent
        strip = box_sprite(int(width), int(height), int(20 * u), (255, 255, 255, 255))
        blit(card, strip, cx, cy, q, 0.85 + 0.15 * overshoot(q))
        size = int(height * 0.62)
        blit(card, self.icon_tile(beat["icon"], size, a), cx - width / 2 + size * 0.5 + 20 * u, cy, q)
        digits = "".join(c for c in beat.get("big", "") if c.isdigit())
        share = int(digits) / 100 if "%" in beat.get("big", "") and digits and int(digits) <= 100 else None
        left, full = cx - width / 2 + size + 46 * u, width - size - 78 * u
        pulse = share if share is not None else 1.0
        grow = ease((t - beat["start"] - 0.6) / 0.8)
        blit(card, box_sprite(int(full), int(16 * u), int(8 * u), (*mix(a, WHITE, 0.8), 255)), left + full / 2, cy, q)
        part = full * pulse * grow
        if part > 18 * u:
            blit(card, box_sprite(int(part), int(16 * u), int(8 * u), (*a, 255)), left + part / 2, cy, q)

    def scene_app(self, frame, beat, t, local, number):
        """A phone rises and shows the idea on its screen."""
        u, w, h, k = self.u, self.w, self.h, self.k
        card = self.backdrop("app").copy()
        self.dust(card, t, 16, mix(self.accent, (200, 205, 205), 0.6), number, 9, 12)
        key = ("phone", id(beat))
        if key not in self.cache:
            self.cache[key] = self.phone(beat)
        p = overshoot(local / 0.55)
        blit(card, self.cache[key], w / 2, h * 0.40 + (1 - p) * h * 0.55 + math.sin(t * 1.6) * 5 * u)
        small = Look("wide", 31 * k, 700, INK, shadow=0.0, lead=1.25, reveal="rise")
        self.block(card, self.words_for(beat, self.looks["big"], lead=small), w / 2, h * 0.75, t, anchor="top", tall=0.2)
        return card

    def phone(self, beat):
        u, a = self.u, self.accent
        w, h = int(min(self.w, self.h * 9 / 16) * 0.52), int(self.h * 0.56)
        screen = vertical(w, h, mix(a, WHITE, 0.10), mix(a, (0, 0, 0), 0.5))
        digits = "".join(c for c in beat.get("big", "") if c.isdigit() or c in ".,%$").strip(".,")
        if beat["type"] == "stat" and digits:
            look = Look("wide", 1, 900, WHITE, shadow=0.15)
            size = min(h * 0.22, w * 0.8 / look.width(digits, 100) * 100)
            blit(screen, studio.row_sprite(digits, look, size), w / 2, h * 0.42)
        else:
            blit(screen, self.icon_tile(beat["icon"], int(w * 0.5), mix(a, WHITE, 0.25)), w / 2, h * 0.40)
        for i in range(4):  # dock
            blit(screen, box_sprite(int(w * 0.14), int(w * 0.14), int(w * 0.035), (255, 255, 255, 70 + i * 22)),
                 w * (0.2 + 0.2 * i), h * 0.91)
        blit(screen, box_sprite(int(w * 0.32), int(h * 0.032), int(h * 0.016), (0, 0, 0, 255)), w / 2, h * 0.036)
        rim = int(11 * u)
        image = Image.new("RGBA", (w + rim * 2, h + rim * 2), (0, 0, 0, 0))
        body = Image.new("RGB", image.size, (16, 18, 18))
        image.paste(body, (0, 0), round_mask(image.width, image.height, int(62 * u)))
        image.paste(Image.fromarray(screen), (rim, rim), round_mask(w, h, int(52 * u)))
        return Sprite(image.rotate(3.5, Image.BICUBIC, expand=True))

    def scene_market(self, frame, beat, t, local, number):
        """A price tag on a thread, or a product card, in front of the blurred street."""
        u, w, h, k, a = self.u, self.w, self.h, self.k, self.accent
        card = (self.soft(frame, 0.8) * 0.30).astype(np.uint8)
        card = self.corner(card, a, 1.0, 1.0, 0.8, 0.5 * ease(local / 0.5))
        card = self.corner(card, a, 0.0, 0.05, 0.5, 0.25 * ease(local / 0.5))
        drop = overshoot(local / 0.5)
        swing = 7 * math.exp(-local * 1.6) * math.sin(local * 7)
        digits = "".join(c for c in beat.get("big", "") if c.isdigit() or c in ".,%$ ").strip(" .,")
        key = ("tag", id(beat))
        if key not in self.cache:
            m = min(w, h * 9 / 16)
            tw, th = int(m * 0.52), int(m * 0.60)
            image = Image.new("RGBA", (tw * 2, th * 2), (0, 0, 0, 0))
            pen = ImageDraw.Draw(image)
            cut = tw * 0.36
            pen.polygon([(cut, 0), (tw * 2 - cut, 0), (tw * 2, cut), (tw * 2, th * 2), (0, th * 2), (0, cut)], fill=(250, 250, 248, 255))
            pen.ellipse((tw - 20 * u, 34 * u, tw + 20 * u, 74 * u), fill=(60, 50, 40, 255))
            image = image.resize((tw, th), Image.LANCZOS)
            front = np.asarray(image.convert("RGB")).copy()
            if beat["type"] == "stat" and digits:
                look = Look("tall", 1, 700, mix(a, (190, 40, 0), 0.5), shadow=0.0, sy=1.25)
                size = min(th * 0.5, tw * 0.84 / look.width(digits, 100) * 100)
                blit(front, studio.row_sprite(digits, look, size), tw / 2, th * 0.58)
            else:
                blit(front, tinted_icon(beat["icon"], int(tw * 0.55), mix(a, (190, 60, 0), 0.4)), tw / 2, th * 0.58)
            art = Image.fromarray(front).convert("RGBA")
            art.putalpha(image.getchannel("A"))
            hang = Image.new("RGBA", (tw, th * 2), (0, 0, 0, 0))  # its middle is the hole, so it swings from there
            hang.alpha_composite(art, (0, th - int(27 * u)))
            self.cache[key] = hang
        hang, y = self.cache[key], h * 0.20 * drop - h * 0.1 * (1 - drop)
        string = int(max(2, y))
        x = w / 2
        card[:string, int(x):int(x) + max(1, int(2 * u))] = (214, 206, 190)
        blit(card, Sprite(hang.rotate(swing, Image.BICUBIC) if abs(swing) > 0.1 else hang), x, y)
        self.block(card, self.words_for(beat, self.looks["big"]), w / 2, h * 0.58, t, anchor="top", tall=0.3)
        return card

    def scene_marker(self, frame, beat, t, local, number):
        """Charcoal page, a marker runs under the key words."""
        u, w, h, k = self.u, self.w, self.h, self.k
        card = self.backdrop("marker").copy()
        p = ease(local / 0.5)
        line = int(h * 0.15)
        card[line:line + max(2, int(2 * u)), int(w * 0.08):int(w * (0.08 + 0.84 * p))] = (150, 150, 146)
        blit(card, self.icon_tile(beat["icon"], int(250 * u), self.accent, INK), w / 2,
             h * 0.32 + (1 - overshoot(local / 0.45)) * 110 * u, p)
        alt = self.looks["alt"]
        big = Look(alt.font, alt.size * 1.25, alt.weight, INK, shadow=0.0, sy=1.15, upper=True, lead=1.14, box=self.accent, reveal="wipe")
        rows = self.words_for(beat, big, lead=Look("serif", 52 * k, 600, WHITE, shadow=0.2, lead=1.1, reveal="wipe"),
                              sub=Look("wide", 31 * k, 700, WHITE, shadow=0.2, lead=1.3, reveal="rise"))
        self.block(card, rows, w / 2, h * 0.47, t, anchor="top", tall=0.36)
        return card

    def scene_cream(self, frame, beat, t, local, number):
        """Black and white footage out of focus, a glowing card in front."""
        u, w, h, k = self.u, self.w, self.h, self.k
        grey = (self.soft(frame, 0.75) @ np.float32((0.3, 0.59, 0.11)) * 0.5)[..., None]
        card = np.broadcast_to(grey, frame.shape).astype(np.uint8).copy()
        p, pop = ease(local / 0.3), overshoot((local - 0.05) / 0.45)
        light = mix(self.accent, WHITE, 0.2)
        cy, scale = h * 0.45, 0.8 + 0.2 * pop
        for dx in (-0.17, 0.17):
            base.panel(card, w / 2 + dx * w * pop, cy, w * 0.5 * scale, h * 0.35 * scale, 26 * u, mix(light, (70, 68, 30), 0.5), u, p * 0.6, 0.6, 0.2)
        fill = box_sprite(int(w * 0.62 * scale), int(h * 0.42 * scale), int(28 * u), (*mix(self.accent, (52, 50, 14), 0.88), 240))
        base.panel(card, w / 2, cy, w * 0.62 * scale, h * 0.42 * scale, 28 * u, light, u, p, 0.5, 0.9)
        blit(card, fill, w / 2, cy, p * 0.9, 0.985)
        blit(card, tinted_icon(beat["icon"], int(120 * u), light), w / 2, cy - h * 0.12, p, 0.7 + 0.3 * pop)
        big = self.looks["big"] if beat["type"] == "stat" else Look(
            "tall", 76 * k, 700, light, shadow=0.2, sy=1.2, upper=True, lead=1.0, track=-0.02, reveal="blur")
        small = Look("wide", 29 * k, 700, WHITE, shadow=0.3, lead=1.15, track=-0.03, reveal="blur")
        self.block(card, self.words_for(beat, big, lead=small), w / 2, cy + h * 0.065, t, limit=0.52, tall=0.25)
        return card

    def scene_paper(self, frame, beat, t, local, number):
        """White sheet: a thin line of text, a drawn arrow, the answer in blue."""
        u, w, h, k, a = self.u, self.w, self.h, self.k, self.accent
        card = self.backdrop("paper").copy()
        pop = overshoot(local / 0.4)
        size = int(190 * u)
        tile = box_sprite(size, size, int(38 * u), (255, 255, 255, 255), (224, 228, 236, 255), 2 * u)
        y = h * 0.25
        blit(card, box_sprite(size, size, int(38 * u), (40, 60, 110, 60), blur=int(16 * u)), w / 2, y + 14 * u, ease(local / 0.3))
        blit(card, tile, w / 2, y, ease(local / 0.2), 0.7 + 0.3 * pop)
        blit(card, tinted_icon(beat["icon"], int(size * 0.56), a), w / 2, y, ease(local / 0.2), 0.7 + 0.3 * pop)
        thin = Look("italic", 42 * k, 600, INK, shadow=0.0, lead=1.15, reveal="rise")
        stat = beat["type"] == "stat"
        big = Look("wide", 88 * k, 900, mix(a, (0, 0, 60), 0.15), mix(a, WHITE, 0.2), shadow=0.1, lead=1.1, grad="v", reveal="type")
        key = ("sheet", id(beat))
        if key not in self.cache:
            lead = (beat.get("lead") or "") if stat else ""
            self.cache[key] = [Row(timed(lead, beat["start"] + 0.15, 0.08), thin)]
        lead = self.cache[key]
        if lead[0].words:
            self.block(card, lead, w / 2, h * 0.40, t, tall=0.1)
        self.arrow(card, w / 2, h * 0.445, h * 0.075, ease((local - 0.25) / 0.45))
        main = [r for r in self.words_for(beat, big, lead=thin) if r is not self.words_for(beat, big)[0] or not (stat and lead[0].words)]
        key = ("main", id(beat))
        if key not in self.cache:
            self.cache[key] = main
        self.block(card, self.cache[key], w / 2, h * 0.55, t, anchor="top", tall=0.32)
        return card

    def arrow(self, frame, x, y, length, p):
        """Curly hand-drawn arrow that grows with p."""
        if p <= 0.02:
            return
        u = self.u
        points = [(math.sin(i / 40 * math.pi * 3) * 15 * u * (1 - i / 60), i / 40 * length) for i in range(41)]
        points = points[:max(2, int(41 * p))]
        size = int(length * 1.5)
        image = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
        pen = ImageDraw.Draw(image)
        line = [(size + px * 2, size * 0.3 + py * 2) for px, py in points]
        pen.line(line, fill=(*INK, 255), width=max(3, int(7 * u)), joint="curve")
        if p > 0.9:
            tx, ty = line[-1]
            for side in (-1, 1):
                pen.line([(tx + side * 20 * u, ty - 22 * u), (tx, ty)], fill=(*INK, 255), width=max(3, int(7 * u)))
        blit(frame, Sprite(image.resize((size, size), Image.LANCZOS)), x, y + size * 0.35)

    def scene_fresh(self, frame, beat, t, local, number):
        """Light grey page with drifting red light; the speaker in a red frame."""
        u, w, h, k, a = self.u, self.w, self.h, self.k, self.accent
        card = self.backdrop("fresh").copy()
        for i, (x0, y0) in enumerate(((0.75, 0.3), (0.25, 0.78))):
            self.glow_spot(card, x0 + 0.10 * math.sin(t * 0.6 + i * 2), y0 + 0.04 * math.cos(t * 0.5 + i))
        p, pop = ease(local / 0.3), overshoot(local / 0.45)
        bw, bh = w * 0.56, h * 0.36
        y = h * 0.29 + (1 - pop) * 90 * u
        if beat["type"] == "window":
            blit(card, self.icon_tile(beat["icon"], int(260 * u), a), w / 2, y, p, 0.8 + 0.2 * pop)
        else:
            blit(card, box_sprite(int(bw + 12 * u), int(bh + 12 * u), int(46 * u), (*a, 255)), w / 2, y, p)
            blit(card, self.picture(frame, bw, bh, self.focus(frame, number), 40 * u), w / 2, y, p)
        bar = ease((local - 0.2) / 0.3)
        for dx, part, color in ((-44, 46, a), (36, 104, mix(a, WHITE, 0.4))):
            if bar > 0.05:
                blit(card, box_sprite(max(2, int(part * bar * u)), int(8 * u), int(4 * u), (*color, 255)), w / 2 + dx * u, h * 0.50)
        big = self.looks["big"]
        main = Look("sans", 120 * k, 900, big.color, big.color2, shadow=0.14, lead=1.02, track=-0.05, grad="h", reveal="blur")
        dark = Look("sans", 38 * k, 800, INK, shadow=0.0, lead=1.2, track=-0.02, reveal="rise")
        self.block(card, self.words_for(beat, main, lead=dark), w / 2, h * 0.53, t, anchor="top", tall=0.32, limit=0.9)
        return card

    def glow_spot(self, card, cx, cy):
        key = "spot"
        if key not in self.cache:
            size = int(self.w * 0.8)
            y, x = np.mgrid[0:size, 0:size].astype(np.float32) / size - 0.5
            alpha = np.clip(1 - np.hypot(x, y) * 2, 0, 1) ** 1.6 * 110
            rgb = np.broadcast_to(np.uint8(self.accent), (size, size, 3))
            self.cache[key] = Sprite(Image.fromarray(np.dstack([rgb, alpha.astype(np.uint8)]), "RGBA"))
        blit(card, self.cache[key], cx * self.w, cy * self.h)

    # --- cards over the footage -----------------------------------------

    def title(self, frame, beat, t, spot, clean, number):
        """In "paper" the opening words stand above the head when there is room."""
        if self.style == "paper" and beat["type"] == "hero" and spot["card_room"] > 0.2:
            key = ("over", id(beat))
            if key not in self.cache:
                start = beat["start"] + 0.05
                self.cache[key] = ([Row(timed(beat["big"], beat["key_at"], 0.14), self.looks["alt"])],
                                   [Row(timed(beat["lead"], start, 0.1), self.looks["small"])])
            big, lead = self.cache[key]
            opacity = min(1.0, max(0.0, (beat["end"] - t) / 0.14))
            self.block(frame, big, self.w / 2, spot["top"] * 0.62, t, opacity, 0.92, tall=0.15)
            if lead[0].words:
                self.block(frame, lead, self.w / 2, self.spot_y(spot), t, opacity, top=self.chin(spot))
            return
        super().title(frame, beat, t, spot, clean, number)

    def pill(self, frame, beat, t, spot, number):
        u, w, h, k, a, style = self.u, self.w, self.h, self.k, self.accent, self.style
        local = t - beat["start"]
        shown = ease(local / 0.22) * min(1.0, max(0.0, (beat["end"] - t) / 0.15))
        pop = overshoot(local / 0.38)
        light = mix(a, WHITE, 0.2)
        # plate, its border, title, explanation, icon tile, icon, corner radius
        skins = {
            "glass": (None, None, Look("sans", 42 * k, 700, WHITE), (*a,), None, WHITE, 34),
            "gift": ((242, 233, 216, 250), a, Look("serif", 46 * k, 700, mix(a, (110, 62, 0), 0.6), shadow=0), (96, 82, 60),
                     mix(a, (150, 100, 30), 0.4), WHITE, 14),
            "present": ((255, 255, 255, 250), None, Look("wide", 38 * k, 800, INK, shadow=0), (92, 100, 112), a, WHITE, 24),
            "app": ((*mix(a, (0, 0, 0), 0.1), 250), None, Look("wide", 38 * k, 800, WHITE, shadow=0), (226, 244, 232),
                    (255, 255, 255), mix(a, (0, 0, 0), 0.2), 30),
            "market": ((250, 250, 248, 250), None, Look("tall", 56 * k, 700, mix(a, (190, 40, 0), 0.5), shadow=0, upper=True),
                       (70, 70, 72), a, WHITE, 26),
            "marker": ((96, 96, 94, 225), None, Look("tall", 58 * k, 700, a, shadow=0.3, upper=True), WHITE, a, INK, 24),
            "cream": ((*mix(a, (52, 50, 14), 0.88), 238), light, Look("tall", 56 * k, 700, light, shadow=0.2, upper=True),
                      WHITE, None, light, 26),
            "paper": ((*a, 250), None, Look("italic", 42 * k, 800, WHITE, shadow=0), (226, 236, 255), WHITE, a, 60),
            "fresh": ((255, 255, 255, 250), a, Look("sans", 42 * k, 900, a, shadow=0, track=-0.02), INK, a, WHITE, 60),
        }[style]
        fill, line, look, sub_color, tile, icon_color, radius = skins
        key = ("pill", id(beat))
        if key not in self.cache:
            look.reveal, look.lead = "blur" if style == "cream" else "rise", 1.1
            sub = Look("wide" if style in ("present", "app", "marker") else "sans", 27 * k, 600, sub_color, shadow=0, lead=1.25, reveal="rise")
            at = beat["start"] + 0.12
            rows = [Row(timed(beat["title"], at, 0.08), look, align="left"),
                    Row(timed(beat["sub"], at + 0.35, 0.06), sub, align="left")]
            rows = studio.fit_rows([r for r in rows if r.words], 0.62 * w)
            self.cache[key] = (rows, max(r.width() for r in rows), sum(r.height() for r in rows))
        rows, text_w, text_h = self.cache[key]
        icon = int(92 * u)
        box_w, box_h = text_w + icon + 78 * u, max(icon + 34 * u, text_h + 44 * u)
        room = spot["card_room"] * h
        if style in ("marker", "fresh", "app", "cream") and room > box_h + 0.08 * h:
            cy = max(0.06 * h + box_h / 2, room - box_h / 2 - 0.05 * h)
        else:
            cy = max(self.spot_y(spot) + 0.05 * h, self.chin(spot) + box_h / 2 + 0.02 * h)
        cx, scale = w / 2, 0.8 + 0.2 * pop
        if style in ("present", "app"):
            cx += (1 - pop) * w * 0.3
        if fill is None or style == "cream":
            base.panel(frame, cx, cy, box_w * scale, box_h * scale, radius * u, line or (190, 176, 150), u, shown, 0.3,
                       0.8 if line else 0.12)
        if fill is not None:
            plate = box_sprite(int(box_w), int(box_h), int(min(radius * u, box_h / 2)), fill,
                               (*line, 255) if line and style != "cream" else None, 3 * u)
            blit(frame, plate, cx, cy, shown, scale)
        ix = cx - (box_w / 2 - icon / 2 - 22 * u) * scale
        if tile:
            blit(frame, self.icon_tile(beat["icon"], icon, tile, icon_color), ix, cy, shown, 0.6 + 0.4 * pop)
        else:
            blit(frame, tinted_icon(beat["icon"], int(icon * 0.72), icon_color), ix, cy, shown, 0.6 + 0.4 * pop)
        self.block(frame, rows, cx - box_w / 2 + icon + 44 * u, cy, t, shown, limit=2.0)

    # --- frame ----------------------------------------------------------

    def draw(self, frame, t):
        frame = super().draw(frame, t)
        if self.style == "market" and any(b["type"] in ("hero", "punch", "cta") and b["key_at"] <= t < b["end"] for b in self.beats):
            frame = self.corner(frame, self.accent, 1.0, 1.0, 0.45, 0.35)
        if self.style == "fresh":
            high = max(4, int(7 * self.u))
            y, part = self.h - int(26 * self.u), int(self.w * 0.94 * min(1.0, t / max(1.0, self.length)))
            left = int(self.w * 0.03)
            frame[y:y + high, left:left + max(2, part)] = self.accent
        return frame
