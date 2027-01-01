package tj.jarvis;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

/** Keeps Jarvis listening for its name while other apps are used or the screen is off. */
public final class JarvisService extends Service {
    static final String PREF = "always";
    private static final String CHANNEL = "always", STOP = "stop";

    /** Android lets the microphone service start only while the app is on the screen. */
    static void start(Context context) {
        context.startForegroundService(new Intent(context, JarvisService.class));
    }

    static void stop(Context context) {
        Engine engine = Engine.get(context);
        engine.prefs.edit().putBoolean(PREF, false).apply();
        engine.always(false);
        context.stopService(new Intent(context, JarvisService.class));
    }

    @Override
    public void onCreate() {
        super.onCreate();
        channel(this);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        Engine engine = Engine.get(this);
        if (intent != null && STOP.equals(intent.getAction())) {
            engine.quiet();
            stop(this);
            return START_NOT_STICKY;
        }
        try {
            if (Build.VERSION.SDK_INT >= 30) startForeground(1, notification(engine.status()), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            else startForeground(1, notification(engine.status()));
        } catch (RuntimeException e) { // restarted by Android without the app on the screen: the microphone is not allowed
            Log.w("jarvis", "service", e);
            remind(this);
            stopSelf();
            return START_NOT_STICKY;
        }
        getSystemService(NotificationManager.class).cancel(2);
        engine.onStatus(() -> getSystemService(NotificationManager.class).notify(1, notification(engine.status())));
        engine.always(true);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        Engine engine = Engine.get(this);
        engine.onStatus(() -> { });
        engine.always(false);
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private static void channel(Context context) {
        NotificationChannel channel = new NotificationChannel(CHANNEL, "Ҳамеша омода", NotificationManager.IMPORTANCE_LOW);
        context.getSystemService(NotificationManager.class).createNotificationChannel(channel);
    }

    private static PendingIntent open(Context context) {
        return PendingIntent.getActivity(context, 0, new Intent(context, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification notification(String text) {
        PendingIntent stop = PendingIntent.getService(this, 1, new Intent(this, JarvisService.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_mic).setContentTitle("Ҷарвис")
                .setContentText(text).setContentIntent(open(this)).setOngoing(true).setOnlyAlertOnce(true).setShowWhen(false)
                .addAction(new Notification.Action.Builder(null, "Хомӯш кардан", stop).build()).build();
    }

    /** After a restart of the phone Android asks for one touch before the microphone may be used. */
    private static void remind(Context context) {
        channel(context);
        context.getSystemService(NotificationManager.class).notify(2, new Notification.Builder(context, CHANNEL)
                .setSmallIcon(R.drawable.ic_mic).setContentTitle("Ҷарвис хобидааст").setContentText("Як бор пахш кунед, то боз гӯш кунад")
                .setContentIntent(open(context)).setAutoCancel(true).build());
    }

    public static final class Boot extends BroadcastReceiver {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
            if (context.getSharedPreferences("jarvis", Context.MODE_PRIVATE).getBoolean(PREF, false)) remind(context);
        }
    }
}
