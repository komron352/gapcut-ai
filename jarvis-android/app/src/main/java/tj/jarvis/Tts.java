package tj.jarvis;

import ai.onnxruntime.OnnxTensor;
import ai.onnxruntime.OrtEnvironment;
import ai.onnxruntime.OrtSession;
import java.io.File;
import java.nio.FloatBuffer;
import java.nio.LongBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashMap;
import java.util.Map;

/** Tajik text to speech on the phone (Meta MMS, VITS). The text must already be plain Tajik letters. */
final class Tts {
    static final int RATE = 16000;
    private final OrtEnvironment env = OrtEnvironment.getEnvironment();
    private final OrtSession session;
    private final Map<Character, Long> ids = new HashMap<>();

    Tts(File folder) throws Exception {
        OrtSession.SessionOptions options = new OrtSession.SessionOptions();
        options.setIntraOpNumThreads(4);
        session = env.createSession(new File(folder, "tts.onnx").getPath(), options);
        byte[] text = Files.readAllBytes(new File(folder, "tts_tokens.txt").toPath());
        for (String line : new String(text, StandardCharsets.UTF_8).split("\n")) {
            if (line.length() > 2) ids.put(line.charAt(0), Long.parseLong(line.substring(2).trim()));
        }
    }

    float[] speak(String text) throws Exception {
        long[] x = new long[2 * text.length() + 1];
        int n = 1; // every letter stands between two blanks (0)
        for (char c : text.toCharArray()) {
            Long id = ids.get(c);
            if (id == null) continue;
            x[n] = id;
            n += 2;
        }
        if (n == 1) return new float[0];
        x = java.util.Arrays.copyOf(x, n);
        try (OnnxTensor ids = OnnxTensor.createTensor(env, LongBuffer.wrap(x), new long[]{1, n});
             OnnxTensor length = OnnxTensor.createTensor(env, LongBuffer.wrap(new long[]{n}), new long[]{1});
             OnnxTensor noise = scalar(0.667f);
             OnnxTensor scale = scalar(1f);
             OnnxTensor noiseW = scalar(0.8f);
             OrtSession.Result out = session.run(Map.of("x", ids, "x_length", length,
                     "noise_scale", noise, "length_scale", scale, "noise_scale_w", noiseW))) {
            FloatBuffer buffer = ((OnnxTensor) out.get(0)).getFloatBuffer();
            float[] audio = new float[buffer.remaining()];
            buffer.get(audio);
            return audio;
        }
    }

    private OnnxTensor scalar(float value) throws Exception {
        return OnnxTensor.createTensor(env, FloatBuffer.wrap(new float[]{value}), new long[]{1});
    }
}
