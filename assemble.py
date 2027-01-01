"""Builds one video from several takes: what to keep, in which order, and how to cut it.

All times are seconds on the joined timeline (clip 1, then clip 2, ...). bot.py runs the
commands and the LLM; this file holds the decisions, so they can be checked without either.
"""

import difflib
import re

FPS = 30
PHRASE_GAP = 0.40      # a longer pause starts a new phrase
PHRASE_WORDS = 22
SILENT_CLIP = 3.0      # seconds kept of a clip where nobody speaks
SAME_TEXT = 0.84       # phrases this similar are takes of the same line

SYSTEM_PROMPT = (
    "You are a video editor who assembles one short video from raw takes. The speech is Tajik or "
    "Russian and was transcribed automatically, so words may be misspelled. You get numbered phrases "
    "with their clip number and length. Choose what to remove: repeated takes of the same line (keep "
    "the best complete one, normally the last), false starts and broken sentences, talk to the camera "
    "crew ('one more time', 'are you recording?', 'боз як бор', 'давай ещё раз'), and phrases off the "
    "main topic. Keep everything else: if unsure, keep the phrase. Never remove prices, contacts or "
    "the final call to action. Also give the clip order that tells the story best: hook first, call to "
    "action last; keep the given order when it already makes sense. Answer only with JSON: "
    '{"remove":[phrase numbers],"order":[clip numbers]}.'
)

# Talk between takes. Only a phrase that is nothing else is removed by the rules.
RETAKE = re.compile(
    r"^(?:ну |хайр |давай(?:те)? |биё |биёед )?(?:боз як бор|боз як бори дигар|аз нав|аз сари нав|ещ[её] раз(?:ок)?|"
    r"заново|снова|стоп|ист|сначала|ещ[её] один дубль)(?: давай(?:те)?| гӯям| мегӯям| скажу)?$"
)


def _plain(text):
    return re.sub(r"[\W_]+", "", str(text).lower())


def clip_offsets(lengths):
    offsets, cursor = [], 0.0
    for length in lengths:
        offsets.append(cursor)
        cursor += length
    return offsets


def clip_at(moment, lengths):
    for index, offset in enumerate(clip_offsets(lengths)):
        if moment < offset + lengths[index]:
            return index
    return len(lengths) - 1


def make_phrases(words, lengths):
    """Split timed words into phrases; a phrase never crosses a clip border."""
    phrases = []
    for item in words:
        clip = clip_at((item["start"] + item["end"]) / 2, lengths)
        last = phrases[-1] if phrases else None
        ended = last and re.search(r"[.!?…]$", last["words"][-1]["word"])
        if (not last or last["clip"] != clip or ended or len(last["words"]) >= PHRASE_WORDS
                or item["start"] - last["end"] > PHRASE_GAP):
            phrases.append({"clip": clip, "start": item["start"], "end": item["end"], "words": [item]})
        else:
            last["words"].append(item)
            last["end"] = item["end"]
    for number, phrase in enumerate(phrases):
        phrase["id"] = number
        phrase["text"] = " ".join(w["word"] for w in phrase["words"])
    return phrases


def repeated_phrases(phrases):
    """Ids of earlier takes: the same line, or its unfinished start, is said again later."""
    removed = set()
    for index, phrase in enumerate(phrases):
        tokens = [t for t in (_plain(w["word"]) for w in phrase["words"]) if t]
        if len(phrases) > 1 and RETAKE.match(" ".join(tokens)):
            removed.add(phrase["id"])
            continue
        if len(tokens) < 3:
            continue
        for later in phrases[index + 1:]:
            other = [t for t in (_plain(w["word"]) for w in later["words"]) if t]
            if len(other) < len(tokens) - 1:
                continue
            if [t for t in tokens if t.isdigit()] != [t for t in other if t.isdigit()][:len(tokens)]:
                continue  # different prices or numbers are different lines
            a, whole = " ".join(tokens), " ".join(other)
            start = " ".join(other[:len(tokens)])
            if max(difflib.SequenceMatcher(None, a, whole).ratio(),
                   difflib.SequenceMatcher(None, a, start).ratio()) >= SAME_TEXT:
                removed.add(phrase["id"])
                break
    return removed


def prompt_for(phrases, clip_count, limit):
    lines = [f"Clips: {clip_count}. The result must be at most {limit:.0f} seconds."]
    lines += [f"{p['id']} [clip {p['clip'] + 1}, {p['end'] - p['start']:.1f}s] {p['text']}" for p in phrases]
    return "\n".join(lines)


def read_answer(raw, phrases, clip_count):
    """Turn the LLM answer into (removed ids, clip order); None when it is not usable."""
    if not isinstance(raw, dict) or not isinstance(raw.get("remove"), list):
        return None
    removed = {i for i in raw["remove"] if type(i) is int and 0 <= i < len(phrases)}
    spoken = sum(p["end"] - p["start"] for p in phrases)
    kept = sum(p["end"] - p["start"] for p in phrases if p["id"] not in removed)
    if kept < min(3.0, spoken) or kept < 0.15 * spoken:
        return None  # it wants to delete nearly everything
    order = raw.get("order")
    valid = (isinstance(order, list) and all(type(i) is int for i in order)
             and sorted(order) == list(range(1, clip_count + 1)))
    return removed, [i - 1 for i in order] if valid else list(range(clip_count))


def plan(phrases, lengths, removed, order, limit):
    """Return (segments [(start, end)], shortened) in the final order."""
    offsets = clip_offsets(lengths)
    segments, total, shortened = [], 0.0, False
    for clip in order:
        low, high = offsets[clip], offsets[clip] + lengths[clip]
        mine = [p for p in phrases if p["clip"] == clip]
        ranges = []
        if not mine:
            ranges = [[low, min(high, low + SILENT_CLIP)]]
        elif len(lengths) == 1 and not removed:
            ranges = [[low, high]]  # nothing to remove: pauses are handled by the normal cut
        for index, phrase in enumerate(mine if not ranges else []):
            if phrase["id"] in removed:
                continue
            # Breathing room around the words, but never into the neighbouring phrase.
            before = mine[index - 1]["end"] if index else low
            after = mine[index + 1]["start"] if index + 1 < len(mine) else high
            start = max(phrase["start"] - 0.18, (before + phrase["start"]) / 2, low)
            end = min(phrase["end"] + 0.28, (after + phrase["end"]) / 2, high)
            neighbour = index and mine[index - 1]["id"] not in removed
            if neighbour and ranges:
                ranges[-1][1] = end
            else:
                ranges.append([start, end])
        for start, end in ranges:
            if total + end - start > limit:
                shortened = True
                # End on a phrase border, not in the middle of a sentence.
                fits = [p["end"] + 0.1 for p in mine
                        if p["start"] >= start - 0.2 and total + p["end"] + 0.1 - start <= limit]
                end = fits[-1] if fits else (start + limit - total if not segments else start)
            frames = int((end - start) * FPS)
            if frames >= FPS // 3:
                segments.append((start, start + frames / FPS))
                total += frames / FPS
            if shortened:
                return segments, True
    return segments, shortened


def move_words(words, segments):
    """Timed words on the timeline of the assembled video."""
    moved, cursor = [], 0.0
    for start, end in segments:
        for item in words:
            if start <= (item["start"] + item["end"]) / 2 < end:
                a = cursor + max(0.0, item["start"] - start)
                b = cursor + min(end, item["end"]) - start
                moved.append(dict(item, start=a, end=max(b, a + 0.04)))
        # The pause that separated the sentences is cut out, so mark the end for the captions.
        if moved and not re.search(r"[.!?…,:;]$", moved[-1]["word"]):
            moved[-1]["word"] += "."
        cursor += end - start
    return moved


def keeps_all(segments, lengths):
    return len(segments) == 1 and len(lengths) == 1 and segments[0][1] - segments[0][0] >= lengths[0] - 0.2


def audio_command(source, has_audio, length, output):
    """Exact-length mono audio of one clip (silence when it has none)."""
    inputs = ["-i", str(source)] if has_audio else ["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono"]
    return ["ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error", *inputs,
            "-map", "0:a:0", "-vn", "-af", "apad", "-t", f"{length:.3f}",
            "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(output)]


def segment_command(source, has_audio, start, length, width, height, output):
    """One kept piece. Every piece has the same format, so they can be joined without re-encoding."""
    inputs = ["-ss", f"{start:.3f}", "-i", str(source)]
    if not has_audio:
        inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    fade = max(0.0, length - 0.02)
    return ["ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error", *inputs,
            "-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0",
            "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
                   f"setsar=1,fps={FPS},format=yuv420p,tpad=stop_mode=clone:stop_duration=2",
            "-af", f"aresample=48000,aformat=channel_layouts=stereo,apad,"
                   f"afade=t=in:d=0.02,afade=t=out:st={fade:.3f}:d=0.02",
            "-t", f"{length:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
            "-c:a", "pcm_s16le", str(output)]


def join_command(list_file, output, audio_only=False):
    codecs = ["-c:a", "pcm_s16le"] if audio_only else ["-c:v", "copy", "-c:a", "aac", "-b:a", "160k"]
    return ["ffmpeg", "-y", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(list_file), *codecs, str(output)]
