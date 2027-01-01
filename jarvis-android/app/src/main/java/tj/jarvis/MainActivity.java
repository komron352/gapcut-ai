package tj.jarvis;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.view.HapticFeedbackConstants;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.util.List;
import org.json.JSONObject;

/** The screen: shows the page and passes messages between it and the engine. */
public class MainActivity extends Activity implements Engine.Ui {
    private static final int TALK = 1, ALWAYS = 2;
    private static final List<String> JSON = List.of("sound", "tool", "reply");
    private Engine engine;
    private WebView web;
    private boolean page;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        engine = Engine.get(this);
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0);
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.ground));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                open(new Intent(Intent.ACTION_VIEW, request.getUrl()));
                return true; // nothing but our own page is ever opened inside the app
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                page = true;
                engine.attach(MainActivity.this);
                event("pending", "");
            }
        });
        setContentView(web);
        web.loadUrl("file:///android_asset/ui/index.html");
    }

    @Override
    protected void onStart() {
        super.onStart();
        engine.visible(true);
        if (engine.prefs.getBoolean(JarvisService.PREF, false) && !engine.always()) {
            if (allowed(Manifest.permission.RECORD_AUDIO)) JarvisService.start(this);
            else JarvisService.stop(this); // the permission was taken back in the phone's settings
        }
        event("pending", "");
    }

    @Override
    protected void onResume() { // also after Android's own permission windows
        super.onResume();
        event("rights", "");
    }

    @Override
    protected void onStop() {
        super.onStop();
        engine.visible(false);
    }

    @Override
    protected void onDestroy() {
        engine.detach(this);
        if (!engine.always()) engine.quiet();
        web.destroy();
        super.onDestroy();
    }

    private boolean allowed(String permission) {
        return checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (!allowed(Manifest.permission.RECORD_AUDIO)) {
            event("error", "Барои гап задан ба микрофон иҷозат диҳед.");
            event("rights", "");
        } else if (code == TALK) {
            engine.listen();
        } else {
            turnOn();
        }
    }

    private void turnOn() {
        engine.prefs.edit().putBoolean(JarvisService.PREF, true).apply();
        engine.always(true);
        JarvisService.start(this);
        event("rights", "on");
    }

    /** From the engine, on the main thread. */
    @Override
    public void event(String name, String data) {
        if (!page || isDestroyed()) return;
        web.evaluateJavascript("J.on('" + name + "'," + (JSON.contains(name) ? data : JSONObject.quote(data)) + ")", null);
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("J.back()", handled -> {
            if (!"true".equals(handled)) moveTaskToBack(true);
        });
    }

    private void open(Intent intent) {
        try {
            startActivity(intent);
        } catch (ActivityNotFoundException e) {
            event("error", "Дар ин телефон чунин саҳифа нест.");
        }
    }

    /** Everything the page can ask for. Each method returns at once; answers come through J.on(). */
    private final class Bridge {
        @JavascriptInterface
        public void listen() {
            if (allowed(Manifest.permission.RECORD_AUDIO)) engine.listen();
            else runOnUiThread(() -> requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, TALK));
        }

        @JavascriptInterface
        public void stopListening() {
            engine.finishListening();
        }

        @JavascriptInterface
        public void cancel() {
            engine.cancelListening();
            engine.quiet();
        }

        @JavascriptInterface
        public void ask(int id, String text, String history) {
            engine.quiet();
            engine.ask(id, text, history);
        }

        @JavascriptInterface
        public void speak(String text) {
            engine.cancelListening();
            engine.say(text);
        }

        /** Conversations held while the screen was closed. */
        @JavascriptInterface
        public String pending() {
            return engine.takePending();
        }

        @JavascriptInterface
        public void always(boolean on) {
            runOnUiThread(() -> {
                if (!on) {
                    JarvisService.stop(MainActivity.this);
                    event("rights", "");
                } else if (allowed(Manifest.permission.RECORD_AUDIO)
                        && (Build.VERSION.SDK_INT < 33 || allowed(Manifest.permission.POST_NOTIFICATIONS))) {
                    turnOn();
                } else if (Build.VERSION.SDK_INT < 33) {
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, ALWAYS);
                } else {
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS}, ALWAYS);
                }
            });
        }

        @JavascriptInterface
        public String rights() {
            return "{\"always\":" + engine.prefs.getBoolean(JarvisService.PREF, false)
                    + ",\"windows\":" + Settings.canDrawOverlays(MainActivity.this)
                    + ",\"battery\":" + getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(getPackageName()) + "}";
        }

        @SuppressLint("BatteryLife") // a voice assistant that waits for its name really needs it
        @JavascriptInterface
        public void allow(String what) {
            Uri app = Uri.parse("package:" + getPackageName());
            runOnUiThread(() -> open(new Intent(what.equals("windows") ? Settings.ACTION_MANAGE_OVERLAY_PERMISSION
                    : Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, app)));
        }

        @JavascriptInterface
        public String settings() {
            return engine.settings();
        }

        @JavascriptInterface
        public void saveSettings(String json) {
            engine.prefs.edit().putString("settings", json).apply();
        }

        @JavascriptInterface
        public void haptic(String kind) {
            int effect = kind.equals("done") && Build.VERSION.SDK_INT >= 30 ? HapticFeedbackConstants.CONFIRM
                    : kind.equals("start") ? HapticFeedbackConstants.LONG_PRESS : HapticFeedbackConstants.VIRTUAL_KEY;
            runOnUiThread(() -> web.performHapticFeedback(effect));
        }

        @JavascriptInterface
        public void openLink(String url) {
            if (url.startsWith("https://")) runOnUiThread(() -> open(new Intent(Intent.ACTION_VIEW, Uri.parse(url))));
        }
    }
}
