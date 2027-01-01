package tj.jarvis;

import java.util.Arrays;

/** Waits for the name "Ҷарвис" and records questions. Knows nothing about Android, so it can be tested with sound files. */
final class Ears {
    interface Mic {
        /** Fills one block of sound; false when nobody has to listen any more. */
        boolean read(short[] block) throws Exception;

        long now();
    }

    interface Host {
        boolean always();

        /** Thinking or speaking: nothing is meant for us, and our own voice is not a question. */
        boolean busy();

        void listening();

        void sound(float[] block);

        /** The name was heard. */
        void called();

        /** Only the name was heard: a short signal that the question may follow. */
        void ready();

        void recognizing();

        /** A question was expected but nobody spoke. */
        void nothing();

        void heard(String text);
    }

    private static final int PAUSE_MS = 800;      // silence that ends a question
    private static final int NAME_PAUSE_MS = 400; // silence after which the name is looked for
    private static final int NAME_MS = 2200;      // or this much speech
    private static final int NAME_ALONE_MS = 1100;
    private static final int ECHO_MS = 300;
    private static final int WAIT_MS = 7000;

    private final Host host;
    private final Vad vad = new Vad();
    private final short[] raw = new short[Vad.BLOCK];
    private final float[] block = new float[Vad.BLOCK];
    private volatile boolean question; // the next words are for Jarvis
    private volatile boolean finish;   // what was said is enough
    private volatile boolean cancel;
    private volatile int patience;

    Ears(Host host) {
        this.host = host;
    }

    void ask(int patienceMs) {
        patience = patienceMs;
        finish = cancel = false;
        question = true;
    }

    boolean asked() {
        return question;
    }

    void finish() {
        finish = true;
    }

    void cancel() {
        if (question) cancel = true;
    }

    void reset() {
        question = finish = cancel = false;
    }

    private boolean next(Mic mic) throws Exception {
        if (!mic.read(raw)) return false;
        for (int i = 0; i < raw.length; i++) block[i] = raw[i] / 32768f;
        return true;
    }

    void run(Asr asr, Mic mic) throws Exception {
        boolean shown = false; // the question is being recorded
        boolean ignore = false; // this speech has no name in it
        int waited = 0;
        long deafUntil = 0;
        vad.reset();
        while (next(mic)) {
            if (host.busy()) deafUntil = mic.now() + ECHO_MS;
            if (cancel) {
                reset();
                shown = false;
                vad.reset();
                host.nothing();
                continue;
            }
            if (mic.now() < deafUntil) {
                vad.reset();
                ignore = false;
                continue;
            }
            if (question) {
                if (!shown) {
                    shown = true;
                    ignore = false;
                    waited = 0;
                    vad.reset();
                    host.listening();
                }
                boolean speech = vad.feed(block);
                host.sound(block);
                waited += 50;
                if (!speech && !finish && waited < patience) continue;
                if (speech && !finish && !vad.full() && vad.silentMs() < PAUSE_MS) continue;
                float[] audio = vad.audio();
                reset();
                shown = false;
                vad.reset();
                if (!speech) {
                    host.nothing();
                    continue;
                }
                host.recognizing();
                host.heard(asr.transcribe(audio));
                continue;
            }
            shown = false;
            if (!host.always()) continue;
            boolean speech = vad.feed(block);
            boolean ended = speech && vad.silentMs() >= NAME_PAUSE_MS;
            if (ignore) {
                if (ended) ignore = false;
                if (ended || vad.full()) vad.reset();
                continue;
            }
            if (!speech || !ended && vad.lengthMs() < NAME_MS) continue;
            float[] start = vad.audio();
            String command = null;
            for (int ms : new int[]{NAME_MS, NAME_MS / 2}) { // the next words sometimes spoil the name, so also without them
                int size = ms * Asr.RATE / 1000;
                if (command == null && (ms == NAME_MS || start.length > size)) {
                    command = Wake.command(asr.glance(Arrays.copyOf(start, Math.min(start.length, size))));
                }
            }
            if (command == null) {
                ignore = !ended;
                if (ended) vad.reset();
                continue;
            }
            host.called();
            // The question may follow: then it is already being recorded. After the name alone people pause a little longer.
            int pause = command.isEmpty() ? NAME_ALONE_MS : PAUSE_MS;
            while (vad.silentMs() < pause && !vad.full() && !question && next(mic)) {
                vad.feed(block);
                host.sound(block);
            }
            if (question) continue; // the button was pressed meanwhile
            host.recognizing();
            String careful = Wake.command(asr.transcribe(vad.audio()));
            vad.reset();
            if (careful != null) command = careful;
            if (command.isEmpty()) {
                host.ready();
                deafUntil = mic.now() + ECHO_MS; // the signal is not a word
                ask(WAIT_MS);
            } else {
                host.heard(command);
            }
        }
    }
}
