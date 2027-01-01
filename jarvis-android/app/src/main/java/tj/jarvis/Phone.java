package tj.jarvis;

import android.app.KeyguardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.net.Uri;
import android.os.BatteryManager;
import android.provider.AlarmClock;
import android.provider.Settings;
import java.util.Locale;
import java.util.function.Consumer;
import org.json.JSONObject;

/** What Jarvis can do with the phone. Calls and messages are only prepared: the person presses the button. */
public final class Phone {
    private final Engine engine;
    private final Context context;
    private final Consumer<String> listener;

    Phone(Engine engine, Consumer<String> listener) {
        this.engine = engine;
        context = engine.context;
        this.listener = listener;
    }

    /** jarvis_core.py tells when a tool starts and ends: {"name":..., "phase":"start"|"end", "ok":...} */
    public void event(String json) {
        listener.accept(json);
    }

    /** Called from jarvis_core.py. Returns a short result for the model; an exception means failure. */
    public String run(String action, String json) throws Exception {
        String result = act(action, new JSONObject(json));
        boolean window = !action.equals("battery") && !action.equals("flashlight");
        boolean locked = window && context.getSystemService(KeyguardManager.class).isKeyguardLocked();
        return locked ? result + " The phone is locked: the user will see it after unlocking." : result;
    }

    private String act(String action, JSONObject a) throws Exception {
        switch (action) {
            case "open_app":
                return openApp(a.getString("name"));
            case "set_alarm":
                start(new Intent(AlarmClock.ACTION_SET_ALARM)
                        .putExtra(AlarmClock.EXTRA_HOUR, a.getInt("hour"))
                        .putExtra(AlarmClock.EXTRA_MINUTES, a.optInt("minute"))
                        .putExtra(AlarmClock.EXTRA_MESSAGE, a.optString("label"))
                        .putExtra(AlarmClock.EXTRA_SKIP_UI, true));
                return "The alarm was sent to the clock app.";
            case "set_timer":
                start(new Intent(AlarmClock.ACTION_SET_TIMER)
                        .putExtra(AlarmClock.EXTRA_LENGTH, a.getInt("seconds"))
                        .putExtra(AlarmClock.EXTRA_SKIP_UI, true));
                return "The timer was sent to the clock app.";
            case "open_calendar":
                start(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_CALENDAR));
                return "The calendar is open.";
            case "dial":
                start(new Intent(Intent.ACTION_DIAL, Uri.fromParts("tel", a.getString("number"), null)));
                return "The dialer is open with the number; the user has to press call.";
            case "write_sms":
                start(new Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", a.optString("number"), null))
                        .putExtra("sms_body", a.getString("text")));
                return "The message is written but NOT sent; the user has to press send.";
            case "open_url":
                Uri uri = Uri.parse(a.getString("url"));
                if (!"https".equals(uri.getScheme()) && !"http".equals(uri.getScheme())) {
                    throw new IllegalArgumentException("only http and https links");
                }
                start(new Intent(Intent.ACTION_VIEW, uri));
                return "The page is open.";
            case "open_map":
                start(new Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(a.getString("query")))));
                return "The map is open.";
            case "flashlight":
                return flashlight(a.getBoolean("on"));
            case "battery":
                BatteryManager battery = context.getSystemService(BatteryManager.class);
                return battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY) + "%"
                        + (battery.isCharging() ? ", charging" : "");
            default:
                throw new IllegalArgumentException("unknown action " + action);
        }
    }

    private void start(Intent intent) {
        // Android silently ignores windows opened from the background without this permission.
        if (!engine.isVisible() && !Settings.canDrawOverlays(context)) {
            throw new IllegalStateException("not done: the user must first open the Ҷарвис app, go to Профил and press "
                    + "«Иҷозат: кушодани барномаҳо»");
        }
        context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    private String openApp(String name) {
        String wanted = name.toLowerCase(Locale.ROOT).trim();
        Intent launcher = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        ResolveInfo best = null;
        StringBuilder labels = new StringBuilder();
        for (ResolveInfo app : context.getPackageManager().queryIntentActivities(launcher, 0)) {
            String label = app.loadLabel(context.getPackageManager()).toString();
            String low = label.toLowerCase(Locale.ROOT);
            labels.append(label).append(", ");
            if (low.equals(wanted)) {
                best = app;
                break;
            }
            if (best == null && !wanted.isEmpty()
                    && (low.contains(wanted) || app.activityInfo.packageName.contains(wanted))) best = app;
        }
        if (best == null) return "No such app. Installed apps: " + labels;
        start(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
                .setClassName(best.activityInfo.packageName, best.activityInfo.name));
        return "Opened " + best.loadLabel(context.getPackageManager());
    }

    private String flashlight(boolean on) throws Exception {
        CameraManager cameras = context.getSystemService(CameraManager.class);
        for (String id : cameras.getCameraIdList()) {
            if (Boolean.TRUE.equals(cameras.getCameraCharacteristics(id).get(CameraCharacteristics.FLASH_INFO_AVAILABLE))) {
                cameras.setTorchMode(id, on);
                return on ? "The flashlight is on." : "The flashlight is off.";
            }
        }
        return "This phone has no flashlight.";
    }
}
