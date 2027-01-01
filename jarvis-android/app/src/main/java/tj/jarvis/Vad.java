package tj.jarvis;

import java.util.Arrays;

/** Finds where speech starts and ends. Gets sound in blocks of 50 ms. */
final class Vad {
    static final int BLOCK = Asr.RATE / 20;
    private static final int BEFORE = 10; // blocks kept from before the speech
    private final float[] audio = new float[60 * Asr.RATE];
    private double noise = 0.01;
    private int size, recent, silent;
    private boolean speech;

    /** Returns true while a person is speaking or has just paused. */
    boolean feed(float[] block) {
        double sum = 0;
        for (float v : block) sum += v * v;
        double level = Math.sqrt(sum / block.length);
        // The quietest recent level is the room; speech is clearly above it.
        noise = level < noise ? level : Math.min(0.03, noise * 1.01 + 1e-5);
        boolean loud = level > Math.max(0.008, noise * 3);
        recent = (recent << 1 | (loud ? 1 : 0)) & 31;
        silent = loud ? 0 : silent + 1;
        if (!speech && Integer.bitCount(recent) >= 3) speech = true;
        if (!speech && size >= BEFORE * BLOCK) {
            System.arraycopy(audio, BLOCK, audio, 0, size - BLOCK);
            size -= BLOCK;
        }
        if (size + block.length <= audio.length) {
            System.arraycopy(block, 0, audio, size, block.length);
            size += block.length;
        }
        return speech;
    }

    boolean speech() {
        return speech;
    }

    int silentMs() {
        return silent * 50;
    }

    int lengthMs() {
        return size * 1000 / Asr.RATE;
    }

    boolean full() {
        return size + BLOCK > audio.length;
    }

    float[] audio() {
        return Arrays.copyOf(audio, size);
    }

    void reset() {
        size = recent = silent = 0;
        speech = false;
    }
}
