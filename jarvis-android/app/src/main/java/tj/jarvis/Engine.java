package tj.jarvis;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioAttributes;
import android.media.AudioFocusRequest;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.media.ToneGenerator;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Ears, brain and mouth. Lives as long as the process, so it works with the screen closed (see JarvisService).
 * While the screen is open the page leads the conversation; otherwise the engine does it alone and the page catches up later.
 */
final class Engine implements Ears.Host {
    interface Ui {
        void event(String name, String data);
    }

    private static final String TAG = "jarvis";
    private static final int WAIT_MS = 7000;   // for the first word after the button
    private static final int FOLLOW_MS = 5000; // after an answer
    private static final float[] END = new float[0];
    @SuppressLint("StaticFieldLeak") // the application context
    private static Engine engine;

    static synchronized Engine get(Context context) {
        if (engine == null) engine = new Engine(context.getApplicationContext());
        return engine;
    }

    final Context context;
    final SharedPreferences prefs;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService brain = Executors.newSingleThreadExecutor();
    private final ExecutorService mouth = Executors.newSingleThreadExecutor();
    private final Object earsLock = new Object();
    private final Ears ears = new Ears(this);
    private final List<Said> recent = new ArrayList<>();
    private boolean listening;             // the ears thread runs; guarded by earsLock
    private Ui ui;                         // main thread only
    private volatile boolean visible;
    private volatile boolean always;       // wait for the name
    private volatile boolean byVoice;      // the last question was spoken, so go on listening after the answer
    private volatile boolean speaking;
    private volatile int speechId;
    private volatile int work;             // the question being answered, or 0
    private int jobs;
    private Asr asr;                       // used by the ears thread only
    private Tts tts;                       // mouth thread only
    private Runnable onStatus = () -> { };
    private volatile String status = "";

    private Engine(Context context) {
        this.context = context;
        prefs = context.getSharedPreferences("jarvis", Context.MODE_PRIVATE);
        // Warm everything up, so that the first question is not slow.
        brain.execute(() -> {
            try {
                core();
            } catch (Throwable e) {
                broken("Ядрои OpenJarvis кушода нашуд. Барномаро аз нав кушоед.", e);
            }
        });
        mouth.execute(() -> {
            try {
                tts().speak("салом", audio -> true);
                asr();
            } catch (Throwable e) {
                broken("Моделҳои овоз кушода нашуданд. Барномаро аз нав кушоед.", e);
            }
        });
    }

    /* ---- the screen ---- */

    void attach(Ui page) {
        ui = page;
    }

    void detach(Ui page) {
        if (ui == page) ui = null;
    }

    void visible(boolean value) {
        visible = value;
        if (!value && !always) cancelListening();
        if (value && always) openEars(); // in case they were closed by an error
    }

    boolean isVisible() {
        return visible;
    }

    private void send(String event, String data) {
        main.post(() -> {
            if (ui != null) ui.event(event, data);
        });
    }

    private void fail(String message, Throwable e) {
        Log.e(TAG, message, e);
        send("error", message);
    }

    private void broken(String message, Throwable e) {
        Log.e(TAG, message, e);
        send("broken", message);
    }

    /** The line in the notification. */
    void onStatus(Runnable listener) {
        onStatus = listener;
    }

    String status() {
        return status;
    }

    private void status(String text) {
        status = text;
        main.post(onStatus);
    }

    /* ---- what is kept on the phone ---- */

    PyObject core() {
        return Python.getInstance().getModule("jarvis_core");
    }

    private synchronized File models() throws Exception {
        File folder = new File(context.getFilesDir(), "models");
        String[] names = context.getAssets().list("models");
        if (names == null || names.length == 0) return folder; // the emulator build, see build.gradle
        String version = String.valueOf(context.getPackageManager().getPackageInfo(context.getPackageName(), 0).lastUpdateTime);
        File done = new File(folder, "done");
        if (done.exists() && version.equals(new String(Files.readAllBytes(done.toPath())))) return folder;
        folder.mkdirs();
        List<String> wanted = Arrays.asList(names);
        File[] old = folder.listFiles();
        if (old != null) for (File file : old) if (!wanted.contains(file.getName())) file.delete(); // "done" and models of older versions
        byte[] buffer = new byte[1 << 20];
        for (String name : names) {
            try (InputStream in = context.getAssets().open("models/" + name);
                 OutputStream out = new FileOutputStream(new File(folder, name))) {
                for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            }
        }
        Files.write(done.toPath(), version.getBytes());
        return folder;
    }

    private Tts tts() throws Exception {
        if (tts == null) tts = new Tts(models());
        return tts;
    }

    private synchronized Asr asr() throws Exception {
        if (asr == null) asr = new Asr(models());
        return asr;
    }

    String settings() {
        return prefs.getString("settings", "{}");
    }

    /** Conversations held while the screen was closed. */
    synchronized String takePending() {
        String all = prefs.getString("pending", "[]");
        prefs.edit().remove("pending").apply();
        return all;
    }

    private synchronized JSONArray pending() {
        try {
            return new JSONArray(prefs.getString("pending", "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    private synchronized void remember(String asked, JSONObject reply) throws JSONException {
        JSONArray all = pending();
        long now = System.currentTimeMillis();
        all.put(new JSONObject().put("role", "user").put("text", asked).put("time", now));
        boolean bad = reply.has("error");
        all.put(new JSONObject().put("role", bad ? "error" : "assistant").put("text", reply.optString(bad ? "error" : "text"))
                .put("tools", reply.optJSONArray("tools")).put("time", now));
        prefs.edit().putString("pending", all.toString()).apply();
    }

    /** What was said in the last minutes, so that "and tomorrow?" is understood without the page. */
    private String lately() throws JSONException {
        JSONArray result = new JSONArray();
        long since = System.currentTimeMillis() - 10 * 60_000;
        synchronized (recent) {
            for (Said s : recent) if (s.time > since) result.put(new JSONObject().put("role", s.role).put("text", s.text));
        }
        return result.toString();
    }

    private static final class Said {
        final String role, text;
        final long time = System.currentTimeMillis();

        Said(String role, String text) {
            this.role = role;
            this.text = text;
        }
    }

    /* ---- ears ---- */

    void always(boolean on) {
        always = on;
        rest();
        if (on) openEars();
    }

    /** The microphone button. */
    void listen() {
        quiet();
        ears.ask(WAIT_MS);
        openEars();
    }

    void finishListening() {
        ears.finish();
    }

    void cancelListening() {
        ears.cancel();
    }

    private void openEars() {
        synchronized (earsLock) {
            if (listening) return;
            listening = true;
            new Thread(this::hearing, "ears").start();
        }
    }

    private boolean earsNeeded() {
        synchronized (earsLock) {
            listening = always || ears.asked();
            return listening;
        }
    }

    @SuppressLint("MissingPermission") // asked for in MainActivity before the ears open
    private void hearing() {
        AudioRecord mic = null;
        PowerManager.WakeLock awake = context.getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "jarvis:ears");
        awake.setReferenceCounted(false);
        try {
            // Ten seconds of buffer: nothing is lost while the last words are being recognised.
            mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, Asr.RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, 10 * 2 * Asr.RATE);
            mic.startRecording();
            AudioRecord open = mic;
            ears.run(asr(), new Ears.Mic() {
                @Override
                public boolean read(short[] block) {
                    if (!earsNeeded()) return false;
                    if (always) awake.acquire(60_000); // the processor must not sleep with the screen off
                    for (int at = 0; at < block.length; ) {
                        int n = open.read(block, at, block.length - at);
                        if (n <= 0) throw new IllegalStateException("microphone " + n);
                        at += n;
                    }
                    return true;
                }

                @Override
                public long now() {
                    return SystemClock.elapsedRealtime();
                }
            });
        } catch (Throwable e) {
            ears.reset();
            synchronized (earsLock) {
                listening = false;
            }
            fail("Микрофон кушода нашуд. Шояд барномаи дигар онро банд кардааст.", e);
            status("Микрофон банд аст, боз кӯшиш мекунам");
            main.postDelayed(() -> {
                if (always) always(true);
            }, 20_000);
        } finally {
            if (mic != null) mic.release();
            if (awake.isHeld()) awake.release();
        }
    }

    private void rest() {
        status(always ? "«Ҷарвис» гӯед, ман мешунавам" : "");
    }

    /* Ears.Host */

    @Override
    public boolean always() {
        return always;
    }

    @Override
    public boolean busy() {
        return speaking || work != 0;
    }

    @Override
    public void listening() {
        send("state", "listening");
        status("Гӯш мекунам…");
        brain.execute(this::warm);
    }

    @Override
    public void sound(float[] block) {
        if (visible) send("sound", sound(block, 0, block.length));
    }

    @Override
    public void called() {
        send("wake", "");
        status("Гӯш мекунам…");
        brain.execute(this::warm);
    }

    @Override
    public void ready() {
        ToneGenerator tone = new ToneGenerator(AudioManager.STREAM_MUSIC, 70);
        tone.startTone(ToneGenerator.TONE_PROP_ACK, 120);
        main.postDelayed(tone::release, 400);
    }

    @Override
    public void recognizing() {
        send("state", "recognizing");
    }

    @Override
    public void nothing() {
        send("heard", "");
        rest();
    }

    @Override
    public void heard(String text) {
        byVoice = true;
        rest();
        if (visible || text.isEmpty()) {
            send("heard", text);
        } else {
            send("rest", "");
            askAlone(text);
        }
    }

    /* ---- brain ---- */

    private void warm() {
        try {
            core().callAttr("warm", settings());
        } catch (Throwable e) {
            Log.w(TAG, "warm", e);
        }
    }

    /** From the page; id tells it which question is answered. */
    void ask(int id, String text, String history) {
        int job = begin();
        brain.execute(() -> {
            String reply = think(text, history, event -> send("tool", "{\"id\":" + id + "," + event.substring(1)));
            send("reply", "{\"id\":" + id + ",\"data\":" + reply + "}");
            end(job);
        });
    }

    /** The screen is closed or shows another app. */
    private void askAlone(String text) {
        int job = begin();
        brain.execute(() -> {
            try {
                JSONObject reply = new JSONObject(think(text, lately(), event -> { }));
                remember(text, reply);
                send("pending", "");
                if (work == job) say(reply.optString(reply.has("error") ? "error" : "text"));
            } catch (JSONException e) {
                Log.e(TAG, "ask", e);
            } finally {
                end(job);
            }
        });
    }

    private synchronized int begin() {
        status("Фикр мекунам…");
        return work = ++jobs;
    }

    private synchronized void end(int job) {
        if (work != job) return;
        work = 0;
        rest();
    }

    private String think(String text, String history, java.util.function.Consumer<String> listener) {
        try {
            String reply = core().callAttr("ask", text, history, settings(), new Phone(this, listener)).toString();
            String answer = new JSONObject(reply).optString("text");
            if (!answer.isEmpty()) {
                synchronized (recent) {
                    recent.add(new Said("user", text));
                    recent.add(new Said("assistant", answer));
                    while (recent.size() > 12) recent.remove(0);
                }
            }
            return reply;
        } catch (Throwable e) {
            Log.e(TAG, "ask", e);
            return "{\"error\":\"Хатои дохилӣ рӯй дод. Бори дигар кӯшиш кунед.\"}";
        }
    }

    /* ---- mouth ---- */

    /** Stops the voice and forgets the question in work. */
    synchronized void quiet() {
        speechId++;
        speaking = false;
        work = 0;
        rest();
    }

    synchronized void say(String text) {
        int id = ++speechId;
        speaking = true;
        mouth.execute(() -> speak(text, id));
    }

    private synchronized boolean spoken(int id) {
        if (id != speechId) return false;
        speaking = false;
        return true;
    }

    private void speak(String text, int id) {
        BlockingQueue<float[]> queue = new LinkedBlockingQueue<>();
        Thread player = new Thread(() -> play(queue, id), "player");
        AudioManager audio = context.getSystemService(AudioManager.class);
        AudioFocusRequest focus = new AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK).build();
        try {
            if (id == speechId) {
                audio.requestAudioFocus(focus); // music becomes quieter
                player.start();
                long began = System.currentTimeMillis();
                boolean[] first = {true};
                for (PyObject part : core().callAttr("speech_parts", text).asList()) {
                    tts().speak(part.toString(), piece -> {
                        if (first[0]) Log.i(TAG, "voice after " + (System.currentTimeMillis() - began) + " ms");
                        first[0] = false;
                        queue.add(piece);
                        return id == speechId;
                    });
                    if (id != speechId) break;
                    queue.add(new float[Tts.RATE / 6]); // a breath
                }
            }
        } catch (Throwable e) {
            fail("Ҷавобро бо овоз хонда натавонистам.", e);
        } finally {
            queue.add(END);
            try {
                player.join();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
            audio.abandonAudioFocusRequest(focus);
            if (spoken(id)) {
                send("state", "idle");
                if (always && byVoice) { // a talk goes on without the name
                    byVoice = false;
                    send("follow", "");
                    ears.ask(FOLLOW_MS);
                }
            }
        }
    }

    private void play(BlockingQueue<float[]> queue, int id) {
        float[] spoken = new float[Tts.RATE * 180]; // three minutes at most
        int written = 0;
        AudioTrack track = null;
        Thread meter = null;
        try {
            for (float[] piece; (piece = queue.take()) != END; ) {
                if (id != speechId) continue; // empty the queue
                if (written + piece.length > spoken.length) continue;
                if (track == null) {
                    int buffer = Math.max(Tts.RATE, AudioTrack.getMinBufferSize(Tts.RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_FLOAT));
                    track = new AudioTrack.Builder()
                            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                            .setAudioFormat(new AudioFormat.Builder().setSampleRate(Tts.RATE).setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                            .setBufferSizeInBytes(buffer).build(); // a quarter of a second: the sound starts at once
                    track.play();
                    send("state", "speaking");
                    AudioTrack playing = track;
                    meter = new Thread(() -> meter(playing, spoken, id), "meter");
                    meter.start();
                }
                System.arraycopy(piece, 0, spoken, written, piece.length);
                for (int at = 0; at < piece.length && id == speechId; ) {
                    int n = track.write(piece, at, Math.min(800, piece.length - at), AudioTrack.WRITE_BLOCKING);
                    if (n <= 0) throw new IllegalStateException("audio " + n);
                    at += n;
                    written += n;
                }
            }
            if (track != null && id == speechId) {
                track.stop(); // plays what is left in the buffer
                long limit = System.currentTimeMillis() + 1500;
                while (id == speechId && track.getPlaybackHeadPosition() < written && System.currentTimeMillis() < limit) Thread.sleep(30);
            }
        } catch (Throwable e) {
            fail("Садо бароварда нашуд.", e);
        } finally {
            if (meter != null) {
                meter.interrupt();
                try {
                    meter.join();
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            }
            if (track != null) track.release();
        }
    }

    /** Shows the voice at the moment it is heard, not when it is put into the buffer. */
    private void meter(AudioTrack track, float[] spoken, int id) {
        try {
            int block = Tts.RATE / 20;
            while (id == speechId) {
                int at = track.getPlaybackHeadPosition();
                if (at >= block && at <= spoken.length) send("sound", sound(spoken, at - block, at));
                Thread.sleep(45);
            }
        } catch (InterruptedException | IllegalStateException e) {
            // the speech is over
        }
    }

    /** What the page draws: loudness 0..1 and 32 points of the sound wave. */
    private static String sound(float[] audio, int from, int to) {
        double sum = 0;
        for (int i = from; i < to; i++) sum += audio[i] * audio[i];
        StringBuilder text = new StringBuilder("[");
        text.append(Math.round(100 * Math.min(1, 6 * Math.sqrt(sum / Math.max(1, to - from)))) / 100.0).append(",[");
        for (int i = 0; i < 32; i++) {
            double v = audio[from + (int) ((long) (to - from - 1) * i / 31)];
            v = Math.signum(v) * Math.min(1, Math.sqrt(Math.abs(v)) * 1.3); // quiet sounds are visible too
            text.append(i == 0 ? "" : ",").append(Math.round(v * 100) / 100.0);
        }
        return text.append("]]").toString();
    }
}
