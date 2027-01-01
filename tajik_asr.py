"""Free Tajik speech recognition on the server itself.

Model: Tajik Parakeet TDT 110M v1.1 by Peacockery (CC BY 4.0), a fine-tune of NVIDIA Parakeet TDT-CTC 110M,
converted to ONNX int8. It runs as a separate process (python tajik_asr.py <model folder> <wav>), so its
memory is returned at once and a memory shortage cannot stop the bot. Prints JSON: words with times and other hearings.
"""

import difflib
import json
import os
import sys
import time
import wave
from pathlib import Path

RATE, HOP, WINDOW, FFT, MELS = 16000, 160, 400, 512, 80
STEP = 0.08  # seconds per encoder frame
DURATIONS = (0, 1, 2, 3, 4)
PIECE = 24.0  # longest piece of audio in seconds; the memory grows with it
# The small model sometimes loses a part of a phrase. Every piece is heard several times with a little
# silence around it, and the hearing that agrees most with the others wins.
PADS = (0.25, 0.1, 0.5, 0.0)
BUDGET = 90  # seconds; on a slow server later pieces are heard only once


def mel_filters(np):
    """Slaney mel filters, as NeMo makes them."""
    def to_mel(f):
        return np.where(f >= 1000, 15 + np.log(np.maximum(f, 1e-9) / 1000) * 27 / np.log(6.4), f * 3 / 200)

    def to_hz(m):
        return np.where(m >= 15, 1000 * np.exp((m - 15) * np.log(6.4) / 27), m * 200 / 3)

    edges = to_hz(np.linspace(to_mel(np.array(0.0)), to_mel(np.array(RATE / 2)), MELS + 2))
    bins = np.linspace(0, RATE / 2, FFT // 2 + 1)
    up = (bins[None] - edges[:-2, None]) / (edges[1:-1] - edges[:-2])[:, None]
    down = (edges[2:, None] - bins[None]) / (edges[2:] - edges[1:-1])[:, None]
    return np.maximum(0, np.minimum(up, down)) * (2 / (edges[2:] - edges[:-2]))[:, None]


def features(np, audio):
    audio = np.concatenate([audio[:1], audio[1:] - 0.97 * audio[:-1]])
    padded = np.pad(audio, FFT // 2)
    count = len(audio) // HOP
    window = np.zeros(FFT)
    left = (FFT - WINDOW) // 2
    window[left:left + WINDOW] = np.hanning(WINDOW)
    frames = np.stack([padded[i * HOP:i * HOP + FFT] for i in range(count)]) * window
    power = np.abs(np.fft.rfft(frames)) ** 2
    mel = np.log(power @ mel_filters(np).T + 2 ** -24)
    mel = (mel - mel.mean(0)) / (mel.std(0, ddof=1) + 1e-5)
    return mel.T[None].astype(np.float32)


def pieces(np, audio):
    """Cut long audio at the quietest moments."""
    limit, start, result = int(PIECE * RATE), 0, []
    while len(audio) - start > limit:
        part = audio[start + limit // 2:start + limit]
        block = RATE // 20
        loud = np.add.reduceat(part ** 2, np.arange(0, len(part), block))[:len(part) // block]
        smooth = np.convolve(loud, np.ones(5), "same")
        end = start + limit // 2 + int(smooth[2:-2].argmin() + 2) * block + block // 2
        result.append((start, end))
        start = end
    if len(audio) - start > RATE // 5:
        result.append((start, len(audio)))
    return result


class Recognizer:
    def __init__(self, folder):
        import numpy as np
        import onnxruntime as ort
        self.np = np
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        options.add_session_config_entry("session.disable_prepacking", "1")
        options.log_severity_level = 3
        self.encoder, self.decoder, self.joiner = (
            ort.InferenceSession(str(Path(folder) / f"{name}.int8.onnx"), options, providers=["CPUExecutionProvider"])
            for name in ("encoder", "decoder", "joiner"))
        lines = (Path(folder) / "tokens.txt").read_text(encoding="utf-8").splitlines()
        self.tokens = [line.rsplit(" ", 1)[0] for line in lines]

    def decode(self, audio):
        """[(token text, start, end)] of one piece; greedy TDT search."""
        np = self.np
        mel = features(np, audio)
        names = [item.name for item in self.encoder.get_inputs()]
        encoded, length = self.encoder.run(None, {names[0]: mel, names[1]: np.array([mel.shape[2]], np.int64)})[:2]
        blank = len(self.tokens) - 1
        inputs = self.decoder.get_inputs()
        states = [np.zeros([d if isinstance(d, int) and i != 1 else 1 for i, d in enumerate(item.shape)], np.float32)
                  for item in inputs[2:]]

        def predict(token, state):
            feed = {inputs[0].name: np.array([[token]], np.int32), inputs[1].name: np.array([1], np.int32)}
            feed.update({item.name: value for item, value in zip(inputs[2:], state)})
            out = self.decoder.run(None, feed)
            return out[0], out[2:2 + len(state)]

        join = [item.name for item in self.joiner.get_inputs()]
        guess, following = predict(blank, states)
        result, frame, here = [], 0, 0
        while frame < int(length[0]):
            scores = self.joiner.run(None, {join[0]: encoded[:, :, frame:frame + 1], join[1]: guess})[0].reshape(-1)
            token = int(scores[:blank + 1].argmax())
            skip = DURATIONS[int(scores[blank + 1:].argmax())]
            if token != blank:
                result.append((self.tokens[token], frame * STEP, (frame + max(1, skip)) * STEP))
                guess, following = predict(token, following)
                here += 1
            if token == blank or here >= 10:
                skip = max(1, skip)
            if skip:
                here = 0
            frame += skip
        return result

    def hear(self, audio, deadline):
        """The best hearing of one piece and the texts of the other ones."""
        found = []
        for pad in PADS:
            if found and time.monotonic() > deadline:
                break
            tokens = self.decode(self.np.pad(audio, int(pad * RATE)) if pad else audio)
            length = len(audio) / RATE
            found.append([(t, min(length, max(0.0, a - pad)), min(length, max(0.02, b - pad))) for t, a, b in tokens])
        texts = ["".join(t for t, _, _ in tokens) for tokens in found]

        def agreement(i):
            return sum(difflib.SequenceMatcher(None, texts[i], other, autojunk=False).ratio()
                       for j, other in enumerate(texts) if j != i)

        best = max(range(len(found)), key=agreement)
        return found[best], [t.replace("▁", " ").strip() for i, t in enumerate(texts) if i != best]

    def words(self, audio):
        words, others = [], []
        deadline = time.monotonic() + BUDGET
        for start, end in pieces(self.np, audio):
            first = True
            tokens, rest = self.hear(audio[start:end], deadline)
            others.append(rest)
            for text, a, b in tokens:
                a, b = start / RATE + a, start / RATE + b
                if text.startswith("▁") or first:
                    words.append({"word": "", "start": round(a, 3), "end": round(b, 3)})
                    first = False
                words[-1]["word"] += text.replace("▁", "")
                words[-1]["end"] = round(b, 3)
        count = min((len(rest) for rest in others), default=0)
        return {"words": [item for item in words if item["word"].strip()],
                "others": [" ".join(rest[i] for rest in others) for i in range(count)]}


def main():
    try:  # when memory runs out, this process goes first, not the bot
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass
    import numpy as np
    with wave.open(sys.argv[2]) as file:
        audio = np.frombuffer(file.readframes(file.getnframes()), np.int16).astype(np.float32) / 32768
    sys.stdout.write(json.dumps(Recognizer(sys.argv[1]).words(audio), ensure_ascii=False))


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    main()
