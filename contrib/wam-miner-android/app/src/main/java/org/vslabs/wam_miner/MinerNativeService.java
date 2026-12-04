package org.vslabs.wam_miner;

import android.annotation.SuppressLint;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import android.util.Log;

import androidx.annotation.Nullable;
import androidx.core.app.NotificationCompat;

import org.vslabs.model.MinerConfigModel;

import java.util.Timer;
import java.util.TimerTask;

public class MinerNativeService extends Service {
    private static final String TAG = "WAM_APK_SERVICE";
    private static final String CHANNEL_ID = "MinerNativeServiceChannel";
    private static final int NOTIFICATION_ID = 9554;

    public static final String ACTION_START_NATIVE = "org.vslabs.wam_miner.START_NATIVE";
    public static final String ACTION_STOP_NATIVE = "org.vslabs.wam_miner.STOP_NATIVE";
    public static final String ACTION_NATIVE_LOG_BROADCAST = "org.vslabs.wam_miner.NATIVE_LOG_BROADCAST";

    private Timer statReportingTimer;
    private long lastHashCount = 0;

    private final Object logBufferLock = new Object();
    private final StringBuilder logBuffer = new StringBuilder();

    private final Object timerLock = new Object();
    private volatile boolean isStopping = false;


    static {
        System.loadLibrary("wam-miner");
    }

    private native boolean initializeNativeEngine(int threads);

    private native void startPoolMining(String host, int port, String user, String pass);

    private native void terminateNativeEngine();

    private native long getNativeTotalHashes();

    private native long getNativeAcceptedShares();

    private native long getNativeRejectedShares();

    private native long getNativeBlocksFound();

    @androidx.annotation.Keep
    public void dispatchNativeLogToUI(String rawMessage) {
        synchronized (logBufferLock) {
            logBuffer.append(rawMessage).append("\n");
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || intent.getAction() == null) {
            stopSelf();
            return START_NOT_STICKY;
        }

        String action = intent.getAction();

        if (action.equalsIgnoreCase(ACTION_START_NATIVE)) {
            isStopping = false;
            MinerConfigModel config = (MinerConfigModel) intent.getSerializableExtra("CONFIG");
            if (config == null) {
                stopSelf();
                return START_NOT_STICKY;
            }

            // if provided, concatenate worker name to address
            config.address = (config.name != null && !config.name.isEmpty()) ? config.address + "." + config.name : config.address;

            Notification notification = buildForegroundNotification(config.stratum, config.port);
            startForeground(NOTIFICATION_ID, notification);

            executeNativeMinerPipeline(config);
        } else if (action.equalsIgnoreCase(ACTION_STOP_NATIVE)) {
            isStopping = true;
            Log.i(TAG, "Termination request processed. Broadcasting system signals down to windows.");

            // 1. Broadcast the quit message so LogsActivity drops closed automatically if running
            Intent syncQuitIntent = new Intent(ACTION_STOP_NATIVE);
            syncQuitIntent.setPackage(getPackageName());
            sendBroadcast(syncQuitIntent);

            // 2. Tear down the persistent notification canvas
            stopForeground(true);
            stopSelf();
        }

        return START_NOT_STICKY;
    }
    private void executeNativeMinerPipeline(MinerConfigModel config) {
        new Thread(() -> {
            int coresToUse = (config.cores > 0) ? config.cores : 1;
            if (initializeNativeEngine(coresToUse)) {
                if (isStopping) {
                    terminateNativeEngine();
                    return;
                }
                // config.address already contains adress.worker_name (if provided)
                startPoolMining(config.stratum, config.port, config.address, config.name);
                startUIReportingLoop();
            } else {
                stopSelf();
            }
        }).start();
    }

    private void startUIReportingLoop() {
        synchronized (timerLock) {
            if (isStopping) return;
            if (statReportingTimer != null) statReportingTimer.cancel();

            statReportingTimer = new Timer();
            statReportingTimer.schedule(new TimerTask() {
                @Override
                public void run() {
                    if (isStopping) return;
                    long totalHashes = getNativeTotalHashes();
                    long accepted = getNativeAcceptedShares();
                    long rejected = getNativeRejectedShares();
                    long blocks = getNativeBlocksFound();

                    long hashesInWindow = totalHashes - lastHashCount;
                    lastHashCount = totalHashes;
                    double hashrate = hashesInWindow / 10.0;

                    @SuppressLint("DefaultLocale")
                    String statsLine = String.format("[Native Engine] %.2f H/s | Shares Acc: %d | Rej: %d | Blocks: %d | Total Hashes: %d",
                            hashrate, accepted, rejected, blocks, totalHashes);

                    String combinedPayload;
                    synchronized (logBufferLock) {
                        logBuffer.append(statsLine).append("\n");
                        combinedPayload = logBuffer.toString();
                        logBuffer.setLength(0);
                    }

                    Intent intent = new Intent(ACTION_NATIVE_LOG_BROADCAST);
                    intent.setPackage(getPackageName());
                    intent.putExtra("LOG_LINE", combinedPayload);
                    sendBroadcast(intent);
                }
            }, 10000, 10000);
        }
    }


    private Notification buildForegroundNotification(String stratum, int port) {
// 1. Tapping the notification body opens LogsActivity normally
        Intent notificationIntent = new Intent(this, LogsActivity.class);
        notificationIntent.setFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);

        int pendingIntentFlags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;

        PendingIntent contentPendingIntent = PendingIntent.getActivity(
                this, 0, notificationIntent, pendingIntentFlags
        );

// 2. Tapping "Quit Miner" opens LogsActivity with a flag to show the confirmation dialog
        Intent confirmQuitIntent = new Intent(this, LogsActivity.class);
        confirmQuitIntent.setFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        confirmQuitIntent.putExtra("PROMPT_QUIT", true);

        PendingIntent quitPendingIntent = PendingIntent.getActivity(
                this, 1, confirmQuitIntent, pendingIntentFlags
        );

        return new NotificationCompat.Builder(this, CHANNEL_ID)
                .setContentTitle("WAM Miner Service")
                .setContentText("Connected: " + stratum + ":" + port)
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentIntent(contentPendingIntent)
                .setOngoing(true)
                .setPriority(NotificationCompat.PRIORITY_LOW)
                .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Quit Miner", quitPendingIntent)
                .build();
    }

    private void createNotificationChannel() {
        NotificationChannel serviceChannel = new NotificationChannel(
                CHANNEL_ID, "WAM Native Miner Processing Channel", NotificationManager.IMPORTANCE_LOW
        );
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager != null) manager.createNotificationChannel(serviceChannel);
    }

    @Override
    public void onDestroy() {
        isStopping = true;

        synchronized (timerLock) {
            if (statReportingTimer != null) {
                statReportingTimer.cancel();
                statReportingTimer = null;
            }
        }

        synchronized (logBufferLock) {
            logBuffer.setLength(0);
        }

        new Thread(() -> {
            try {
                terminateNativeEngine();
            } catch (Exception e) {
                Log.e(TAG, "Error cleaning native execution context: " + e.getMessage());
            }
        }, "NativeEngineShutdownThread").start();

        super.onDestroy();
    }

    @Nullable
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
