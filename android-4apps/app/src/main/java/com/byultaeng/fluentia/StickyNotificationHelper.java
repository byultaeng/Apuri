package com.byultaeng.fluentia;

import android.annotation.SuppressLint;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

/**
 * 상단바 고정 알림(Sticky / Ongoing Notification) 도우미.
 *
 * - 설정값은 SharedPreferences("fluentia_prefs")에
 *   sticky_enabled(false) · sticky_level · sticky_day 로 저장한다.
 * - 별도 낮은 중요도 채널(sticky_study, IMPORTANCE_LOW)로 소리·진동 없이 조용히 표시한다.
 * - 알림을 탭하면 앱이 열리고, 알림 안의 '끄기' 버튼으로 바로 끌 수 있다.
 * - 재부팅·앱 업데이트(BootReceiver)와 앱 실행(MainActivity) 때 켜져 있으면 다시 표시한다.
 */
public final class StickyNotificationHelper {

    public static final String KEY_STICKY_ENABLED = "sticky_enabled";
    public static final String KEY_STICKY_LEVEL = "sticky_level";
    public static final String KEY_STICKY_DAY = "sticky_day";
    public static final String CHANNEL_ID = "sticky_study";
    public static final String CHANNEL_NAME = "상단바 고정 알림";
    public static final String ACTION_STICKY_OFF = "com.byultaeng.fluentia.ACTION_STICKY_OFF";
    private static final int STICKY_NOTIFICATION_ID = 5003;
    private static final int STICKY_CONTENT_REQUEST_CODE = 5004;
    private static final int STICKY_OFF_REQUEST_CODE = 5005;

    private StickyNotificationHelper() {}

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(ReminderHelper.PREFS_NAME, Context.MODE_PRIVATE);
    }

    public static boolean isEnabled(Context context) {
        return prefs(context).getBoolean(KEY_STICKY_ENABLED, false);
    }

    public static String getLevel(Context context) {
        String level = prefs(context).getString(KEY_STICKY_LEVEL, "");
        return level == null ? "" : level;
    }

    public static int getDay(Context context) {
        return Math.max(0, prefs(context).getInt(KEY_STICKY_DAY, 0));
    }

    public static void setEnabled(Context context, boolean enabled) {
        prefs(context).edit().putBoolean(KEY_STICKY_ENABLED, enabled).apply();
    }

    public static void setInfo(Context context, String level, int day) {
        prefs(context).edit()
                .putString(KEY_STICKY_LEVEL, level == null ? "" : level)
                .putInt(KEY_STICKY_DAY, Math.max(0, day))
                .apply();
    }

    public static void ensureChannel(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID, CHANNEL_NAME, NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("지금 배우는 레벨과 Day를 상단 알림창에 조용히 계속 표시해요.");
        channel.setSound(null, null);
        channel.enableVibration(false);
        channel.setVibrationPattern(null);
        channel.setShowBadge(false);
        channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        nm.createNotificationChannel(channel);
    }

    /** 고정 알림을 켜고 저장한 뒤 표시한다. (권한 확인은 호출부에서 한다) */
    public static void enable(Context context, String level, int day) {
        setInfo(context, level, day);
        setEnabled(context, true);
        show(context);
    }

    /** 고정 알림을 끄고 저장한 뒤 알림을 즉시 취소한다. */
    public static void disable(Context context) {
        setEnabled(context, false);
        cancel(context);
    }

    /** 레벨·Day만 갱신한다. 켜져 있을 때만 알림을 다시 그린다. */
    public static void update(Context context, String level, int day) {
        setInfo(context, level, day);
        if (isEnabled(context)) show(context);
    }

    /** 켜져 있고 알림 권한이 있으면 상단바 고정 알림을 표시(갱신)한다. */
    @SuppressLint("MissingPermission")
    @SuppressWarnings("deprecation")
    public static void show(Context context) {
        if (!isEnabled(context)) return;
        if (!ReminderHelper.hasNotificationPermission(context)) return;
        ensureChannel(context);
        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;

        String appName = context.getString(R.string.app_name);
        int day = getDay(context);
        String level = getLevel(context);
        String title = day > 0 ? appName + " · Day " + day : appName;
        String body = level.isEmpty() ? "탭해서 이어서 학습하기" : level + " · 탭해서 이어서 학습하기";

        Intent launch = new Intent(context, MainActivity.class);
        launch.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) piFlags |= PendingIntent.FLAG_IMMUTABLE;
        PendingIntent contentIntent = PendingIntent.getActivity(
                context, STICKY_CONTENT_REQUEST_CODE, launch, piFlags);

        Intent off = new Intent(context, StickyNotificationReceiver.class);
        off.setAction(ACTION_STICKY_OFF);
        PendingIntent offIntent = PendingIntent.getBroadcast(
                context, STICKY_OFF_REQUEST_CODE, off, piFlags);

        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(context, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(context);
            builder.setPriority(Notification.PRIORITY_LOW);
        }
        builder.setSmallIcon(R.drawable.ic_launcher_foreground)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setOngoing(true)
                .setAutoCancel(false)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setContentIntent(contentIntent)
                .setCategory(Notification.CATEGORY_STATUS)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .addAction(new Notification.Action.Builder(null, "끄기", offIntent).build());
        nm.notify(STICKY_NOTIFICATION_ID, builder.build());
    }

    public static void cancel(Context context) {
        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.cancel(STICKY_NOTIFICATION_ID);
    }
}
