package io.github.holycritical.u3dconverter;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;

/** Runs while a pack is being converted, so Android does not stop the app halfway. */
public class WorkService extends Service {

    private static final String CHANNEL = "work";
    private PowerManager.WakeLock awake;

    /** Called from shell.py when a conversion starts and ends. */
    public static void busy(Context context, boolean on) {
        Intent intent = new Intent(context, WorkService.class);
        try {
            if (on) {
                context.startService(intent);
            } else {
                context.stopService(intent);
            }
        } catch (IllegalStateException left) {
            // The app was already in the background. It carries on unprotected.
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= 26) {
            getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel(
                    CHANNEL, getString(R.string.channel), NotificationManager.IMPORTANCE_LOW));
            builder = new Notification.Builder(this, CHANNEL);
        } else {
            builder = new Notification.Builder(this);
        }
        Notification notification = builder
                .setSmallIcon(R.drawable.notification)
                .setContentTitle(getString(R.string.working))
                .setOngoing(true)
                .setContentIntent(PendingIntent.getActivity(
                        this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE))
                .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(1, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(1, notification);
        }
        if (awake == null) {
            awake = getSystemService(PowerManager.class)
                    .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "u3dconverter:work");
            awake.acquire(6 * 60 * 60 * 1000L);
        }
        return START_NOT_STICKY;
    }

    /** Android 15 and later allow six hours of this a day. */
    @Override
    public void onTimeout(int id, int type) {
        stopSelf();
    }

    @Override
    public void onDestroy() {
        if (awake != null && awake.isHeld()) {
            awake.release();
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
