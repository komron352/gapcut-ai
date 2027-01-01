"""Render the gallery previews with the bot's own renderer.

python tools/make_previews.py [style id ...] [--source clip.mp4]

Without --source a drawn speaker is used, so no real person appears in the app.
"""

import argparse
import asyncio
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("BOT_TOKEN", "1:" + "A" * 35)  # never used: nothing is sent

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

import bot  # noqa: E402

OUT = ROOT / "web" / "assets" / "styles"
LENGTH = 7.0
PHRASES = [
    (0.1, 0.9, "Шумо медонед, ки"), (0.95, 2.1, "AI монтаж мекунад"),
    (2.2, 2.7, "видеои шумо"), (2.75, 3.6, "худаш тайёр"),
    (3.7, 4.2, "ҳамагӣ дар"), (4.25, 5.2, "30 сония"),
    (5.3, 6.8, "субтитр ва эффект"),
]
KEYS = {"монтаж", "тайёр", "30", "эффект"}
# Word numbers refer to PHRASES.
NEON = {"beats": [
    {"type": "search", "from": 0, "key": 3, "to": 5, "icon": "edit"},
    {"type": "hero", "from": 6, "key": 8, "to": 9},
    {"type": "stat", "from": 10, "key": 12, "to": 13},
    {"type": "pill", "from": 14, "to": 16, "title": "Субтитр ва эффект", "sub": "худкор", "icon": "sparkle"},
]}

# The studio styles also show a full-screen scene; some of them end with a contact.
STUDIO = {"beats": [
    NEON["beats"][0],
    {"type": "window", "from": 6, "to": 9, "title": "Видеои шумо тайёр", "sub": "", "icon": "play"},
    NEON["beats"][2], NEON["beats"][3],
]}
HERO = {"beats": NEON["beats"]}


def timed_words():
    words = []
    for start, end, text in PHRASES:
        tokens = text.split()
        step = (end - start) / len(tokens)
        words += [{"word": t, "start": start + i * step, "end": start + (i + 0.95) * step,
                   "key": t in KEYS} for i, t in enumerate(tokens)]
    return words


def draw_speaker(path, plain=False):
    """A flat illustrated presenter with slight movement. plain: an even light wall."""
    width, height = 360, 640
    room = Image.new("RGB", (width, height))
    pen = ImageDraw.Draw(room)
    for y in range(height):
        k = y / height
        pen.line((0, y, width, y), fill=(int(44 - 20 * k), int(40 - 20 * k), int(66 - 26 * k)))
    for x, y, r, color in ((60, 130, 80, (120, 74, 150)), (320, 220, 90, (52, 86, 140)), (40, 420, 60, (150, 90, 70))):
        pen.ellipse((x - r, y - r, x + r, y + r), fill=color)
    room = Image.new("RGB", room.size, (226, 227, 238)) if plain else room.filter(ImageFilter.GaussianBlur(34))
    process = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "720x1280",
         "-r", "24", "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-t", str(LENGTH), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         "-c:a", "aac", str(path)], stdin=subprocess.PIPE)
    skin, shade, hair = (226, 172, 138), (202, 146, 114), (40, 30, 32)
    for number in range(int(LENGTH * 24)):
        t = number / 24
        image = room.resize((720, 1280), Image.BILINEAR)
        pen = ImageDraw.Draw(image)
        dx, dy = 7 * math.sin(t * 1.5), 4 * math.sin(t * 2.3)
        cx, cy = 360 + dx, 520 + dy
        pen.rounded_rectangle((110 + dx / 2, 735, 610 + dx / 2, 1500), 150, fill=(88, 92, 112))
        pen.rounded_rectangle((308 + dx, 630, 412 + dx, 790), 46, fill=shade)
        pen.pieslice((262 + dx / 2, 690, 458 + dx / 2, 850), 0, 180, fill=(66, 70, 88))
        pen.ellipse((cx - 118, cy - 25, cx - 84, cy + 40), fill=shade)
        pen.ellipse((cx + 84, cy - 25, cx + 118, cy + 40), fill=shade)
        pen.rounded_rectangle((cx - 100, cy - 125, cx + 100, cy + 142), 96, fill=skin)
        pen.pieslice((cx - 112, cy - 165, cx + 112, cy + 55), 180, 360, fill=hair)
        pen.ellipse((cx - 60, cy - 90, cx + 124, cy - 30), fill=hair)
        blink = 2 if 0 < (t % 3.1) < 0.12 else 9
        for side in (-1, 1):
            ex = cx + side * 42
            pen.ellipse((ex - 9, cy + 6 - blink, ex + 9, cy + 6 + blink), fill=(38, 30, 34))
            pen.rounded_rectangle((ex - 22, cy - 24, ex + 22, cy - 16), 4, fill=hair)
        pen.line((cx, cy + 18, cx - 6, cy + 48, cx + 8, cy + 50), fill=shade, width=5)
        mouth = 4 + 10 * abs(math.sin(t * 9))
        pen.ellipse((cx - 30, cy + 86 - mouth, cx + 30, cy + 86 + mouth), fill=(140, 62, 62))
        process.stdin.write(image.tobytes())
    process.stdin.close()
    if process.wait():
        raise RuntimeError("Could not draw the speaker")


def templates():
    text = (ROOT / "web" / "styles.js").read_text(encoding="utf-8")
    return json.loads(re.search(r"= (\[.*\]);", text, re.S).group(1))


async def preview(item, source, work):
    folder = work / item["id"]
    folder.mkdir()
    info, duration = await bot.inspect_video(source)
    options = bot.clean_options(
        item["accent"], "l", "auto", "1", zoom="0", fx="0", sfx="0", font="Montserrat", cut="off",
        anim="mix" if item["style"] in ("brandly", "viral", "keyword") else "",
        broll="off", sound="off", camera="off", music="off",
    )
    full = folder / "full.mp4"
    await bot.render_video(source, full, folder, timed_words(), item["style"], "9:16",
                           info, min(duration, LENGTH), lambda *_: None, options)
    await bot.run_command([
        "ffmpeg", "-y", "-loglevel", "error", "-i", full, "-an", "-vf", "scale=270:480:flags=lanczos",
        "-c:v", "libx264", "-profile:v", "main", "-preset", "veryslow", "-crf", "29", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", OUT / f"{item['id']}.mp4"])
    frame = folder / "frame.png"
    await bot.run_command(["ffmpeg", "-y", "-loglevel", "error", "-ss", "3.3" if item["style"] in bot.reels_style.STYLES else "1.9", "-i", full,
                           "-frames:v", "1", "-vf", "scale=270:480", "-update", "1", frame])
    Image.open(frame).save(OUT / f"{item['id']}.webp", quality=72)
    print(item["id"], (OUT / f"{item['id']}.mp4").stat().st_size // 1024, "KB", flush=True)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    bot.AVAILABLE_FONTS = bot.detect_fonts()

    async def plan(words, duration, contact=""):
        async def answer(*_):
            return STUDIO if current["style"] in ("studio", "glow", "sale", "store", *bot.reels_style.STYLES) else HERO
        return await bot.neon_style.plan_beats(words, duration, answer, contact)

    bot.plan_neon = plan
    current = {}
    OUT.mkdir(parents=True, exist_ok=True)
    chosen = [i for i in templates() if not args.ids or i["id"] in args.ids]
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        source = args.source.resolve() if args.source else work / "speaker.mp4"
        if not args.source:
            # The light studio replaces the background, which is hard to cut from a blurred drawing.
            draw_speaker(source, all(i["id"] == "studio" for i in chosen))
        for item in chosen:
            current["style"] = item["style"]
            await preview(item, source, work)


if __name__ == "__main__":
    asyncio.run(main())
