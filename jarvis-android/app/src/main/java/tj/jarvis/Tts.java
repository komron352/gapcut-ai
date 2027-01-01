package tj.jarvis;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;
import java.io.File;
import java.nio.FloatBuffer;
import java.nio.LongBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.function.Predicate;

/** Tajik text to speech on the phone (Meta MMS, VITS), see tools/make_tts.py. The text must already be plain Tajik letters. */
final class Tts {
    static final int RATE = 16000;
    private static final int HOP = 256;
    /** Frames the sound of one frame depends on, on each side: with them the pieces fit without a seam. */
    private static final int AROUND = 12;
    private static final int FIRST = 30, NEXT = 60;
    private final OrtEnvironment env = OrtEnvironment.getEnvironment();
    private final OrtSession front, back;
    private final Map<Character, Long> ids = new HashMap<>();

    Tts(File folder) throws Exception {
        OrtSession.SessionOptions options = new OrtSession.SessionOptions();
        options.setIntraOpNumThreads(4);
        front = env.createSession(new File(folder, "tts_front.onnx").getPath(), options);
        back = env.createSession(new File(folder, "tts_back.onnx").getPath(), options);
        byte[] text = Files.readAllBytes(new File(folder, "tts_tokens.txt").toPath());
        for (String line : new String(text, StandardCharsets.UTF_8).split("\n")) {
            if (line.length() > 2) ids.put(line.charAt(0), Long.parseLong(line.substring(2).trim()));
        }
    }

    /** Gives the sound to the listener piece by piece, as soon as each is ready, while the listener returns true. */
    void speak(String text, Predicate<float[]> listener) throws Exception {
        long[] x = new long[2 * text.length() + 1];
        int n = 1; // every letter stands between two blanks (0)
        for (char c : text.toCharArray()) {
            Long id = ids.get(c);
            if (id == null) continue;
            x[n] = id;
            n += 2;
        }
        if (n == 1) return;
        float[] frames;
        int bands, count;
        try (OnnxTensor letters = OnnxTensor.createTensor(env, LongBuffer.wrap(Arrays.copyOf(x, n)), new long[]{1, n});
             OnnxTensor length = OnnxTensor.createTensor(env, LongBuffer.wrap(new long[]{n}), new long[]{1});
             OnnxTensor noise = scalar(0.667f);
             OnnxTensor scale = scalar(1f);
             OnnxTensor noiseW = scalar(0.8f);
             OrtSession.Result out = front.run(Map.of("x", letters, "x_length", length,
                     "noise_scale", noise, "length_scale", scale, "noise_scale_w", noiseW))) {
            OnnxTensor z = (OnnxTensor) out.get(0);
            bands = (int) z.getInfo().getShape()[1];
            count = (int) z.getInfo().getShape()[2];
            frames = new float[bands * count];
            z.getFloatBuffer().get(frames);
        }
        String input = back.getInputNames().iterator().next();
        for (int start = 0, size = FIRST; start < count; start += size, size = NEXT) {
            if (count - start < size + FIRST) size = count - start; // no tiny piece at the end
            int from = Math.max(0, start - AROUND), to = Math.min(count, start + size + AROUND);
            float[] piece = new float[bands * (to - from)];
            for (int b = 0; b < bands; b++) System.arraycopy(frames, b * count + from, piece, b * (to - from), to - from);
            try (OnnxTensor z = OnnxTensor.createTensor(env, FloatBuffer.wrap(piece), new long[]{1, bands, to - from});
                 OrtSession.Result out = back.run(Map.of(input, z))) {
                FloatBuffer sound = ((OnnxTensor) out.get(0)).getFloatBuffer();
                float[] audio = new float[size * HOP];
                sound.position((start - from) * HOP);
                sound.get(audio);
                if (!listener.test(audio)) return;
            }
        }
    }

    private OnnxTensor scalar(float value) throws Exception {
        return OnnxTensor.createTensor(env, FloatBuffer.wrap(new float[]{value}), new long[]{1});
    }
}
