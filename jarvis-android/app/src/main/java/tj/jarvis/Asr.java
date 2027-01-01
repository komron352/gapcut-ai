package tj.jarvis;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;
import ai.onnxruntime.TensorInfo;
import java.io.File;
import java.nio.FloatBuffer;
import java.nio.IntBuffer;
import java.nio.LongBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Tajik speech to text on the phone: a port of tajik_asr.py (Tajik Parakeet TDT 110M). Not thread safe. */
final class Asr {
    static final int RATE = 16000;
    private static final int HOP = 160, WINDOW = 400, FFT = 512, MELS = 80, BINS = FFT / 2 + 1;
    private static final int PIECE = 24 * RATE;
    /** The model sometimes loses a part of a phrase, so it listens with different silence around it. */
    private static final double[] PADS = {0.25, 0.1, 0.5};
    /** A fast phone listens three times and lets the hearings vote; a slow one answers after the first. */
    private static final long BUDGET_MS = 700;

    private final OrtEnvironment env = OrtEnvironment.getEnvironment();
    private final OrtSession encoder, decoder, joiner;
    private final List<String> tokens = new ArrayList<>();
    private final double[][] filters = melFilters();
    private final double[] window = new double[FFT];

    Asr(File folder) throws Exception {
        OrtSession.SessionOptions options = new OrtSession.SessionOptions();
        options.setIntraOpNumThreads(4);
        encoder = env.createSession(new File(folder, "encoder.int8.onnx").getPath(), options);
        decoder = env.createSession(new File(folder, "decoder.int8.onnx").getPath(), options);
        joiner = env.createSession(new File(folder, "joiner.int8.onnx").getPath(), options);
        byte[] text = Files.readAllBytes(new File(folder, "tokens.txt").toPath());
        for (String line : new String(text, StandardCharsets.UTF_8).split("\n")) {
            if (!line.isEmpty()) tokens.add(line.substring(0, line.lastIndexOf(' ')));
        }
        int left = (FFT - WINDOW) / 2;
        for (int i = 0; i < WINDOW; i++) window[left + i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (WINDOW - 1));
    }

    String transcribe(float[] audio) throws Exception {
        StringBuilder all = new StringBuilder();
        for (int start = 0; start < audio.length; ) {
            int end = audio.length - start > PIECE ? quietest(audio, start + PIECE / 2, start + PIECE) : audio.length;
            if (end - start > RATE / 5) all.append(hear(audio, start, end)).append(' ');
            start = end;
        }
        return all.toString().trim();
    }

    /** One quick hearing, enough to notice the name. */
    String glance(float[] audio) throws Exception {
        float[] padded = new float[audio.length + RATE / 2];
        System.arraycopy(audio, 0, padded, RATE / 4, audio.length);
        return decode(padded);
    }

    private static int quietest(float[] audio, int from, int to) {
        int block = RATE / 5, best = to;
        double low = Double.MAX_VALUE;
        for (int i = from; i + block <= to; i += block / 4) {
            double sum = 0;
            for (int j = i; j < i + block; j++) sum += audio[j] * audio[j];
            if (sum < low) {
                low = sum;
                best = i + block / 2;
            }
        }
        return best;
    }

    /** The hearing that agrees most with the others. */
    private String hear(float[] audio, int start, int end) throws Exception {
        long began = System.nanoTime();
        List<String> found = new ArrayList<>();
        for (double pad : PADS) {
            if (found.size() == 1 && 3 * (System.nanoTime() - began) > BUDGET_MS * 1_000_000) break; // two cannot vote
            int extra = (int) (pad * RATE);
            float[] padded = new float[end - start + 2 * extra];
            System.arraycopy(audio, start, padded, extra, end - start);
            found.add(decode(padded));
        }
        String best = found.get(0);
        double top = -1;
        for (int i = 0; i < found.size(); i++) {
            double score = 0;
            for (int j = 0; j < found.size(); j++) if (i != j) score += similarity(found.get(i), found.get(j));
            if (score > top) {
                top = score;
                best = found.get(i);
            }
        }
        return best;
    }

    private static double similarity(String a, String b) {
        int[] row = new int[b.length() + 1];
        for (int i = 1; i <= a.length(); i++) {
            int corner = 0;
            for (int j = 1; j <= b.length(); j++) {
                int up = row[j];
                row[j] = a.charAt(i - 1) == b.charAt(j - 1) ? corner + 1 : Math.max(up, row[j - 1]);
                corner = up;
            }
        }
        return a.length() + b.length() == 0 ? 1 : 2.0 * row[b.length()] / (a.length() + b.length());
    }

    private String decode(float[] audio) throws Exception {
        int frames = audio.length / HOP;
        float[] mel = features(audio, frames);
        String[] in = encoder.getInputNames().toArray(new String[0]);
        float[] encoded;
        int size, steps, length;
        try (OnnxTensor x = OnnxTensor.createTensor(env, FloatBuffer.wrap(mel), new long[]{1, MELS, frames});
             OnnxTensor n = OnnxTensor.createTensor(env, LongBuffer.wrap(new long[]{frames}), new long[]{1});
             OrtSession.Result out = encoder.run(Map.of(in[0], x, in[1], n))) {
            OnnxTensor y = (OnnxTensor) out.get(0);
            long[] shape = y.getInfo().getShape();
            size = (int) shape[1];
            steps = (int) shape[2];
            encoded = new float[size * steps];
            y.getFloatBuffer().get(encoded);
            OnnxTensor l = (OnnxTensor) out.get(1);
            length = Math.min(steps, ((Number) java.lang.reflect.Array.get(l.getValue(), 0)).intValue());
        }
        int blank = tokens.size() - 1, here = 0;
        StringBuilder text = new StringBuilder();
        String[] join = joiner.getInputNames().toArray(new String[0]);
        Predictor predictor = new Predictor();
        predictor.step(blank);
        float[] slice = new float[size];
        for (int frame = 0; frame < length; ) {
            for (int i = 0; i < size; i++) slice[i] = encoded[i * steps + frame];
            float[] scores;
            try (OnnxTensor e = OnnxTensor.createTensor(env, FloatBuffer.wrap(slice), new long[]{1, size, 1});
                 OnnxTensor g = OnnxTensor.createTensor(env, FloatBuffer.wrap(predictor.guess), predictor.shape);
                 OrtSession.Result out = joiner.run(Map.of(join[0], e, join[1], g))) {
                scores = floats((OnnxTensor) out.get(0));
            }
            int token = argmax(scores, 0, blank + 1);
            int skip = argmax(scores, blank + 1, scores.length);
            if (token != blank) {
                text.append(tokens.get(token));
                predictor.step(token);
                here++;
            }
            if (token == blank || here >= 10) skip = Math.max(1, skip);
            if (skip > 0) here = 0;
            frame += skip;
        }
        return text.toString().replace('\u2581', ' ').trim();
    }

    private final class Predictor {
        final String[] names = decoder.getInputNames().toArray(new String[0]);
        final long[][] shapes = new long[names.length][];
        final float[][] states = new float[names.length][];
        float[] guess;
        long[] shape;

        Predictor() throws Exception {
            for (int i = 2; i < names.length; i++) {
                long[] s = ((TensorInfo) decoder.getInputInfo().get(names[i]).getInfo()).getShape().clone();
                int count = 1;
                for (int j = 0; j < s.length; j++) {
                    if (s[j] < 0 || j == 1) s[j] = 1;
                    count *= (int) s[j];
                }
                shapes[i] = s;
                states[i] = new float[count];
            }
        }

        void step(int token) throws Exception {
            Map<String, OnnxTensor> feed = new HashMap<>();
            try {
                feed.put(names[0], OnnxTensor.createTensor(env, IntBuffer.wrap(new int[]{token}), new long[]{1, 1}));
                feed.put(names[1], OnnxTensor.createTensor(env, IntBuffer.wrap(new int[]{1}), new long[]{1}));
                for (int i = 2; i < names.length; i++) {
                    feed.put(names[i], OnnxTensor.createTensor(env, FloatBuffer.wrap(states[i]), shapes[i]));
                }
                try (OrtSession.Result out = decoder.run(feed)) {
                    OnnxTensor g = (OnnxTensor) out.get(0);
                    guess = floats(g);
                    shape = g.getInfo().getShape();
                    for (int i = 2; i < names.length; i++) states[i] = floats((OnnxTensor) out.get(i));
                }
            } finally {
                for (OnnxTensor t : feed.values()) t.close();
            }
        }
    }

    private static float[] floats(OnnxTensor tensor) {
        FloatBuffer buffer = tensor.getFloatBuffer();
        float[] result = new float[buffer.remaining()];
        buffer.get(result);
        return result;
    }

    private static int argmax(float[] a, int from, int to) {
        int best = from;
        for (int i = from + 1; i < to; i++) if (a[i] > a[best]) best = i;
        return best - from;
    }

    /** NeMo log-mel features, normalised per band, as [band][frame]. */
    private float[] features(float[] audio, int frames) {
        double[] padded = new double[audio.length + FFT];
        for (int i = 0; i < audio.length; i++) padded[FFT / 2 + i] = i == 0 ? audio[0] : audio[i] - 0.97 * audio[i - 1];
        float[] mel = new float[MELS * frames];
        double[] re = new double[FFT], im = new double[FFT], power = new double[BINS];
        for (int f = 0; f < frames; f++) {
            for (int i = 0; i < FFT; i++) {
                re[i] = padded[f * HOP + i] * window[i];
                im[i] = 0;
            }
            fft(re, im);
            for (int i = 0; i < BINS; i++) power[i] = re[i] * re[i] + im[i] * im[i];
            for (int m = 0; m < MELS; m++) {
                double sum = 0;
                for (int i = 0; i < BINS; i++) sum += power[i] * filters[m][i];
                mel[m * frames + f] = (float) Math.log(sum + Math.pow(2, -24));
            }
        }
        for (int m = 0; m < MELS; m++) {
            double mean = 0, var = 0;
            for (int f = 0; f < frames; f++) mean += mel[m * frames + f];
            mean /= frames;
            for (int f = 0; f < frames; f++) var += Math.pow(mel[m * frames + f] - mean, 2);
            double std = Math.sqrt(var / (frames - 1)) + 1e-5;
            for (int f = 0; f < frames; f++) mel[m * frames + f] = (float) ((mel[m * frames + f] - mean) / std);
        }
        return mel;
    }

    private static void fft(double[] re, double[] im) {
        int n = re.length;
        for (int i = 1, j = 0; i < n; i++) {
            int bit = n >> 1;
            for (; (j & bit) != 0; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) {
                double t = re[i];
                re[i] = re[j];
                re[j] = t;
                t = im[i];
                im[i] = im[j];
                im[j] = t;
            }
        }
        for (int len = 2; len <= n; len <<= 1) {
            for (int k = 0; k < len / 2; k++) {
                double c = Math.cos(-2 * Math.PI * k / len), s = Math.sin(-2 * Math.PI * k / len);
                for (int a = k; a < n; a += len) {
                    int b = a + len / 2;
                    double x = re[b] * c - im[b] * s, y = re[b] * s + im[b] * c;
                    re[b] = re[a] - x;
                    im[b] = im[a] - y;
                    re[a] += x;
                    im[a] += y;
                }
            }
        }
    }

    private static double hz(double mel) {
        return mel >= 15 ? 1000 * Math.exp((mel - 15) * Math.log(6.4) / 27) : mel * 200 / 3;
    }

    private static double[][] melFilters() {
        double top = 15 + Math.log(RATE / 2.0 / 1000) * 27 / Math.log(6.4);
        double[] edges = new double[MELS + 2];
        for (int i = 0; i < edges.length; i++) edges[i] = hz(top * i / (MELS + 1));
        double[][] result = new double[MELS][BINS];
        for (int m = 0; m < MELS; m++) {
            for (int i = 0; i < BINS; i++) {
                double f = i * (RATE / 2.0) / (BINS - 1);
                double up = (f - edges[m]) / (edges[m + 1] - edges[m]);
                double down = (edges[m + 2] - f) / (edges[m + 2] - edges[m + 1]);
                result[m][i] = Math.max(0, Math.min(up, down)) * 2 / (edges[m + 2] - edges[m]);
            }
        }
        return result;
    }
}
