package tj.jarvis;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Bundle;
import android.util.Log;
import android.view.HapticFeedbackConstants;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private static final String TAG = "jarvis";
    private static final int MAX_SPEECH = 60 * Asr.RATE;

    private final ExecutorService ears = Executors.newSingleThreadExecutor();
    private final ExecutorService brain = Executors.newSingleThreadExecutor();
    private final ExecutorService mouth = Executors.newSingleThreadExecutor();
    private volatile boolean recording;
    private volatile int speechId;
    private volatile boolean page;
    private Asr asr;
    private Tts tts;
    private WebView web;
    private SharedPreferences prefs;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("jarvis", MODE_PRIVATE);
        boolean debug = (getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        WebView.setWebContentsDebuggingEnabled(debug);
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.ground));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                startActivity(new Intent(Intent.ACTION_VIEW, request.getUrl()));
                return true; // nothing but our own page is ever opened inside the app
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                page = true;
            }
        });
        setContentView(web);
        web.loadUrl("file:///android_asset/ui/index.html");
        // Warm everything up, so that the first question is not slow.
        ears.execute(() -> {
            try {
                asr();
            } catch (Throwable e) {
                broken("Модели шунавоӣ кушода нашуд. Барномаро аз нав кушоед.", e);
            }
        });
        brain.execute(() -> {
            try {
                core();
            } catch (Throwable e) {
                broken("Ядрои OpenJarvis кушода нашуд. Барномаро аз нав кушоед.", e);
            }
        });
    }

    @Override
    protected void onPause() {
        super.onPause();
        recording = false;
    }

    @Override
    protected void onDestroy() {
        recording = false;
        speechId++;
        ears.shutdown();
        brain.shutdown();
        mouth.shutdown();
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) ears.execute(this::listen);
        else send("error", "Барои гап задан ба микрофон иҷозат диҳед.");
    }

    private void send(String event, String data) {
        boolean json = event.equals("sound") || event.equals("tool") || event.equals("reply");
        String value = json ? data : JSONObject.quote(data);
        runOnUiThread(() -> {
            if (page && !isDestroyed()) web.evaluateJavascript("J.on('" + event + "'," + value + ")", null);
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

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("J.back()", handled -> {
            if (!"true".equals(handled)) moveTaskToBack(true);
        });
    }

    private PyObject core() {
        return Python.getInstance().getModule("jarvis_core");
    }

    private synchronized File models() throws Exception {
        File folder = new File(getFilesDir(), "models");
        String[] names = getAssets().list("models");
        if (names == null || names.length == 0) return folder; // the emulator build, see build.gradle
        String version = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime);
        File done = new File(folder, "done");
        if (done.exists() && version.equals(new String(java.nio.file.Files.readAllBytes(done.toPath())))) return folder;
        folder.mkdirs();
        done.delete();
        byte[] buffer = new byte[1 << 20];
        for (String name : names) {
            try (InputStream in = getAssets().open("models/" + name);
                 OutputStream out = new FileOutputStream(new File(folder, name))) {
                for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            }
        }
        java.nio.file.Files.write(done.toPath(), version.getBytes());
        return folder;
    }

    private Asr asr() throws Exception { // only on the "ears" thread
        if (asr == null) asr = new Asr(models());
        return asr;
    }

    private Tts tts() throws Exception { // only on the "mouth" thread
        if (tts == null) tts = new Tts(models());
        return tts;
    }

    /** Record until the person is silent, then turn the speech into text. */
    @SuppressLint("MissingPermission")
    private void listen() {
        recording = true;
        float[] audio = new float[MAX_SPEECH];
        int size = 0;
        int block = Asr.RATE / 20;
        int buffer = Math.max(AudioRecord.getMinBufferSize(Asr.RATE, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT), block * 8);
        AudioRecord mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, Asr.RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, buffer);
        try {
            mic.startRecording();
            send("state", "listening");
            short[] chunk = new short[block];
            double noise = 0.01;
            int loud = 0, silent = 0;
            while (recording && size + block <= MAX_SPEECH) {
                int n = mic.read(chunk, 0, block);
                if (n <= 0) break;
                double sum = 0;
                for (int i = 0; i < n; i++) {
                    float v = chunk[i] / 32768f;
                    audio[size++] = v;
                    sum += v * v;
                }
                double level = Math.sqrt(sum / n);
                // The quietest recent level is the room; speech is clearly above it.
                noise = level < noise ? level : Math.min(0.03, noise * 1.01 + 1e-5);
                if (level > Math.max(0.008, noise * 3)) {
                    loud++;
                    silent = 0;
                } else {
                    silent++;
                }
                send("sound", sound(audio, size - n, size));
                if (loud >= 4 && silent >= 30) break; // 1.5 s of silence after speech
                if (loud < 4 && silent >= 160) break; // nobody spoke for 8 s
            }
            mic.stop();
            if (loud < 4 && recording) {
                send("heard", "");
                return;
            }
            send("state", "recognizing");
            send("heard", asr().transcribe(java.util.Arrays.copyOf(audio, size)));
        } catch (Throwable e) {
            fail("Овозро гирифта натавонистам.", e);
        } finally {
            recording = false;
            mic.release();
        }
    }

    /** What the page draws: loudness 0..1 and 32 points of the sound wave. */
    static String sound(float[] audio, int from, int to) {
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
            // the track is finished
        }
    }

    private void say(String text, int id) {
        AudioTrack track = null;
        Thread meter = null;
        float[] spoken = new float[Tts.RATE * 180]; // three minutes of voice at most
        try {
            long written = 0;
            for (PyObject part : core().callAttr("speech_parts", text).asList()) {
                if (id != speechId) return;
                float[] audio = tts().speak(part.toString());
                if (id != speechId) return;
                if (audio.length == 0) continue;
                if (track == null) {
                    track = new AudioTrack.Builder()
                            .setAudioAttributes(new AudioAttributes.Builder()
                                    .setUsage(AudioAttributes.USAGE_ASSISTANT)
                                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                            .setAudioFormat(new AudioFormat.Builder().setSampleRate(Tts.RATE)
                                    .setEncoding(AudioFormat.ENCODING_PCM_FLOAT)
                                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                            .setBufferSizeInBytes(Tts.RATE * 4).build();
                    track.play();
                    send("state", "speaking");
                    AudioTrack playing = track;
                    meter = new Thread(() -> meter(playing, spoken, id), "meter");
                    meter.start();
                }
                if (written + audio.length + Tts.RATE > spoken.length) break;
                float[] padded = java.util.Arrays.copyOf(audio, audio.length + Tts.RATE / 5); // a breath
                System.arraycopy(padded, 0, spoken, (int) written, padded.length);
                for (int at = 0; at < padded.length && id == speechId; ) {
                    int n = track.write(padded, at, Math.min(1600, padded.length - at), AudioTrack.WRITE_BLOCKING);
                    if (n <= 0) return;
                    at += n;
                    written += n;
                }
            }
            if (track != null) {
                track.stop(); // plays what is left in the buffer
                long limit = System.currentTimeMillis() + 2000;
                while (id == speechId && track.getPlaybackHeadPosition() < written
                        && System.currentTimeMillis() < limit) Thread.sleep(50);
            }
        } catch (Throwable e) {
            fail("Ҷавобро бо овоз хонда натавонистам.", e);
        } finally {
            if (meter != null) {
                meter.interrupt();
                try {
                    meter.join();
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            }
            if (track != null) {
                if (id != speechId) track.pause();
                track.release();
            }
            if (id == speechId) send("state", "idle");
        }
    }

    /** Everything the page can ask for. Each method returns at once; answers come through J.on(). */
    private final class Bridge {
        @JavascriptInterface
        public void listen() {
            speechId++;
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(() -> requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1));
            } else if (!recording) {
                ears.execute(MainActivity.this::listen);
            }
        }

        @JavascriptInterface
        public void stopListening() {
            recording = false;
        }

        @JavascriptInterface
        public void ask(int id, String text, String history) {
            brain.execute(() -> {
                String reply;
                try {
                    reply = core().callAttr("ask", text, history, settings(), new Phone(MainActivity.this,
                            event -> send("tool", "{\"id\":" + id + "," + event.substring(1)))).toString();
                } catch (Throwable e) {
                    Log.e(TAG, "ask", e);
                    reply = "{\"error\":\"Хатои дохилӣ рӯй дод. Бори дигар кӯшиш кунед.\"}";
                }
                send("reply", "{\"id\":" + id + ",\"data\":" + reply + "}");
            });
        }

        @JavascriptInterface
        public void speak(String text) {
            int id = ++speechId;
            mouth.execute(() -> say(text, id));
        }

        @JavascriptInterface
        public void stopSpeaking() {
            speechId++;
        }

        @JavascriptInterface
        public String settings() {
            return prefs.getString("settings", "{}");
        }

        @JavascriptInterface
        public void saveSettings(String json) {
            prefs.edit().putString("settings", json).apply();
        }

        @JavascriptInterface
        public void haptic(String kind) {
            boolean strong = android.os.Build.VERSION.SDK_INT >= 30;
            int effect = kind.equals("done") && strong ? HapticFeedbackConstants.CONFIRM
                    : kind.equals("start") ? HapticFeedbackConstants.LONG_PRESS : HapticFeedbackConstants.VIRTUAL_KEY;
            runOnUiThread(() -> web.performHapticFeedback(effect));
        }

        @JavascriptInterface
        public void openLink(String url) {
            if (url.startsWith("https://")) startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        }
    }
}
