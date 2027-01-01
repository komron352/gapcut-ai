"""Film burns and light leaks that cover the place where one shot becomes another.

Every clip in assets/transitions is bright on black and has its own sound. It is laid over the
picture with "screen", so black stays transparent, and its brightest frame falls on the cut.
"""

import random
import subprocess
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None

ASSETS = Path(__file__).resolve().parent / "assets" / "transitions"
# name: (length, moment of the brightest frame, where the interesting part is: 0 left .. 1 right)
CLIPS = {
    "film1": (1.68, 0.64, 0.5), "film2": (1.20, 0.78, 0.5), "film3": (1.52, 1.16, 0.3),
    "film4": (1.40, 1.00, 0.1), "film5": (1.16, 0.58, 0.8), "film6": (1.20, 0.88, 0.1),
    "film7": (0.76, 0.12, 1.0), "film8": (0.88, 0.36, 0.5), "film9": (0.92, 0.52, 0.3),
    "film10": (1.16, 0.64, 0.2), "light1": (0.44, 0.16, 0.5), "light2": (0.60, 0.34, 0.9),
    "light3": (0.40, 0.20, 0.5), "light4": (0.48, 0.24, 0.6), "light5": (0.64, 0.44, 0.6),
    "light6": (0.44, 0.24, 0.4),
}
MODES = ("auto", "film", "light")
JOIN_GAP = 1.6  # seconds between two transitions where clips meet
CUT_GAP = 4.0  # on the cuts that an uploaded video already has
REST_GAP = 6.5  # and between the ones inside a continuous shot


def available():
    return [] if np is None else [name for name in CLIPS if (ASSETS / f"{name}.mp4").is_file()]


def plan(words, duration, mode, joins=(), cuts=(), beats=()):
    """[(start, clip name)] from the beginning to the end of the video."""
    names = available()
    if mode not in MODES or not names:
        return []
    last = duration - 1.0
    moments = []  # (time, real cut)

    def free(moment, gap):
        return 0.7 <= moment <= last and all(abs(moment - other) >= gap for other, _ in moments)

    for group, gap in ((joins, JOIN_GAP), (cuts, CUT_GAP)):
        for moment in sorted(group):
            if free(moment, gap):
                moments.append((moment, True))

    # Inside one long shot: between two phrases, away from the moment a big word appears.
    keys = [b.get("key_at", b["start"]) for b in beats]
    breaks = []
    for before, after in zip(words, words[1:]):
        pause = after["start"] - before["end"]
        ended = before["word"].rstrip().endswith((".", "!", "?", "…"))
        if ended or pause > 0.3:
            moment = after["start"] - 0.05
            clash = any(-0.35 < key - moment < 0.3 for key in keys)
            breaks.append((moment, (0 if ended else 1) + (2 if clash else 0)))
    while True:
        # Fill the widest empty stretch until none is left.
        edges = [0.0] + sorted(t for t, _ in moments) + [duration]
        for a, b in sorted(zip(edges, edges[1:]), key=lambda e: e[0] - e[1]):
            inside = [(cost, abs(t - min((a + b) / 2, a + 8)), t) for t, cost in breaks
                      if t - a >= (2.5 if a == 0 else REST_GAP) and free(t, 2.5)
                      and (b == duration or b - t >= REST_GAP)]
            if inside:
                moments.append((min(inside)[2], False))
                break
        else:
            break

    order = random.Random(round(duration * 1000))
    bags = {"film": [], "light": []}
    result = []
    for moment, real in sorted(moments):
        kind = mode if mode != "auto" else ("film" if real else "light")
        if not bags[kind]:
            used = [name for _, name in result[-1:]]
            bags[kind] = [n for n in names if n.startswith(kind) and n not in used] or names[:1]
            order.shuffle(bags[kind])
        # The whole clip must fit before the cut and after it.
        fits = [n for n in bags[kind] if CLIPS[n][1] <= moment and moment - CLIPS[n][1] + CLIPS[n][0] <= duration]
        # One clip at a time: a long one is left out when the previous has not finished.
        ready = result[-1][0] + CLIPS[result[-1][1]][0] if result else 0.0
        fits = [n for n in fits if moment - CLIPS[n][1] >= ready]
        if not fits:
            continue
        bags[kind].remove(fits[0])
        result.append((round(moment - CLIPS[fits[0]][1], 3), fits[0]))
    return result


class Overlay:
    """Draws the clips on frames. Only the one that is playing is in memory, at half size."""

    def __init__(self, points, width, height, fps):
        self.points, self.w, self.h, self.fps = list(points), width, height, fps
        self.small = (max(2, width // 4 * 2), max(2, height // 4 * 2))
        self.index, self.frames = None, None

    def _load(self, index):
        w, h = self.small
        _, _, anchor = CLIPS[self.points[index][1]]
        # A tall picture gets a part of the wide frame, squeezed by a third at most.
        crop = f"crop=w='min(iw,ih*{w}/{h}*1.5)':h=ih:x='(iw-ow)*{anchor}':y=0"
        raw = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i",
             str(ASSETS / f"{self.points[index][1]}.mp4"), "-an",
             "-vf", f"{crop},scale={w}:{h}:flags=bilinear,fps={self.fps}",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=True).stdout
        self.index, self.frames = index, np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)

    def at(self, t):
        """The clip's small frame for this moment, or None."""
        for index, (start, name) in enumerate(self.points):
            if start <= t < start + CLIPS[name][0]:
                if index != self.index:
                    self._load(index)
                number = int((t - start) * self.fps + 1e-6)
                return self.frames[number] if number < len(self.frames) else None
        return None

    def apply(self, frame, t):
        light = self.at(t)
        if light is None:
            return frame
        image = Image.fromarray(light).resize((self.w, self.h), Image.BILINEAR)
        rest = (255 - frame).astype(np.uint16) * (255 - np.asarray(image)).astype(np.uint16)
        return (255 - ((rest + 127) // 255)).astype(np.uint8)


def write_track(points, path, duration, width, height, fps):
    """All clips on one black video of the full length, for the styles that ffmpeg draws."""
    overlay = Overlay(points, width, height, fps)
    w, h = overlay.small
    black = bytes(w * h * 3)
    writer = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
         "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-threads", "1",
         "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for number in range(int(duration * fps) + 1):
            light = overlay.at(number / fps)
            writer.stdin.write(black if light is None else light.tobytes())
        writer.stdin.close()
        if writer.wait(timeout=60):
            raise RuntimeError("The transitions were not written")
    finally:
        if writer.poll() is None:
            writer.kill()
            writer.wait()


def graph(source, target, index, width, height):
    """Lay the track (input number index) over [source]."""
    return (f"[{index}:v]scale={width}:{height}:flags=bilinear,setsar=1,format=gbrp[trlight];"
            f"[{source}]format=gbrp[trbase];"
            f"[trbase][trlight]blend=all_mode=screen:eof_action=pass:repeatlast=0[{target}]")


def sound_cues(points):
    return [(start, name, 1.0) for start, name in points]


def even(items, limit):
    """At most limit items, spread over the whole list instead of only its beginning."""
    if len(items) <= limit:
        return list(items)
    return [items[round(i * (len(items) - 1) / (limit - 1))] for i in range(limit)]
