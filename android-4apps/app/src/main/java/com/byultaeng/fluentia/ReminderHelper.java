package com.byultaeng.fluentia;

import android.annotation.SuppressLint;
import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;

import java.util.Calendar;
import java.util.Locale;

/**
 * 매일 학습 알림 예약·표시·취소 도우미.
 *
 * - 설정값은 SharedPreferences("fluentia_prefs")에 enabled(false)·hour(20)·minute(0)로 저장한다.
 * - SCHEDULE_EXACT_ALARM 권한 없이 AlarmManager.setAndAllowWhileIdle 로 하루 한 번 예약하고,
 *   알림이 울린 뒤 ReminderReceiver 가 다음 날 같은 시각으로 다시 예약한다.
 */
public final class ReminderHelper {

    public static final String PREFS_NAME = "fluentia_prefs";
    public static final String KEY_ENABLED = "enabled";
    public static final String KEY_HOUR = "hour";
    public static final String KEY_MINUTE = "minute";
    public static final String CHANNEL_ID = "study_reminder";
    public static final String CHANNEL_NAME = "학습 알림";
    public static final String ACTION_STUDY_REMINDER = "com.byultaeng.fluentia.ACTION_STUDY_REMINDER";
    public static final int DEFAULT_HOUR = 20;
    public static final int DEFAULT_MINUTE = 0;
    private static final int ALARM_REQUEST_CODE = 4001;
    private static final int NOTIFICATION_REQUEST_CODE = 4002;
    private static final int NOTIFICATION_ID = 4003;

    private ReminderHelper() {}

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    public static boolean isEnabled(Context context) {
        return prefs(context).getBoolean(KEY_ENABLED, false);
    }

    public static int getHour(Context context) {
        return clampHour(prefs(context).getInt(KEY_HOUR, DEFAULT_HOUR));
    }

    public static int getMinute(Context context) {
        return clampMinute(prefs(context).getInt(KEY_MINUTE, DEFAULT_MINUTE));
    }

    public static void setEnabled(Context context, boolean enabled) {
        prefs(context).edit().putBoolean(KEY_ENABLED, enabled).apply();
    }

    public static void setTime(Context context, int hour, int minute) {
        prefs(context).edit()
                .putInt(KEY_HOUR, clampHour(hour))
                .putInt(KEY_MINUTE, clampMinute(minute))
                .apply();
    }

    public static boolean hasNotificationPermission(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true;
        return context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                == PackageManager.PERMISSION_GRANTED;
    }

    public static void ensureChannel(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID, CHANNEL_NAME, NotificationManager.IMPORTANCE_DEFAULT);
        channel.setDescription("매일 학습할 시간을 알려 주는 알림");
        nm.createNotificationChannel(channel);
    }

    /** 오늘 hour:minute 이 지났으면 내일 같은 시각으로 다음 알림을 예약한다. */
    public static void scheduleNext(Context context) {
        if (!isEnabled(context)) return;
        ensureChannel(context);
        Calendar now = Calendar.getInstance();
        Calendar next = Calendar.getInstance();
        next.set(Calendar.HOUR_OF_DAY, getHour(context));
        next.set(Calendar.MINUTE, getMinute(context));
        next.set(Calendar.SECOND, 0);
        next.set(Calendar.MILLISECOND, 0);
        // 이미 지났거나 1분 안에 다시 울릴 상황이면 내일로 넘긴다.
        if (next.getTimeInMillis() - now.getTimeInMillis() < 60000L) {
            next.add(Calendar.DAY_OF_YEAR, 1);
        }
        setAlarm(context, next.getTimeInMillis());
    }

    /** 알림을 표시한 직후 호출: 내일 같은 시각(+1일)으로 다시 예약한다. */
    public static void scheduleNextDay(Context context) {
        if (!isEnabled(context)) return;
        ensureChannel(context);
        Calendar next = Calendar.getInstance();
        next.add(Calendar.DAY_OF_YEAR, 1);
        next.set(Calendar.HOUR_OF_DAY, getHour(context));
        next.set(Calendar.MINUTE, getMinute(context));
        next.set(Calendar.SECOND, 0);
        next.set(Calendar.MILLISECOND, 0);
        setAlarm(context, next.getTimeInMillis());
    }

    private static void setAlarm(Context context, long triggerAtMillis) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        PendingIntent pi = reminderPendingIntent(context);
        // SCHEDULE_EXACT_ALARM 없이 배터리 절전(Doze)에서도 하루 한 번 울리도록 setAndAllowWhileIdle 사용.
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAtMillis, pi);
    }

    public static void cancel(Context context) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        am.cancel(reminderPendingIntent(context));
    }

    private static PendingIntent reminderPendingIntent(Context context) {
        Intent intent = new Intent(context, ReminderReceiver.class);
        intent.setAction(ACTION_STUDY_REMINDER);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(context, ALARM_REQUEST_CODE, intent, flags);
    }

    public static String reminderTitle(Context context) {
        return context.getString(R.string.app_name) + " · 오늘 학습할 시간이에요";
    }

    public static String reminderBody() {
        return "5분만 단어·뉴스 보고 가볍게 이어가요.";
    }

    public static void showTestNotification(Context context) {
        String appName = context.getString(R.string.app_name);
        showNotification(context, appName + " · 테스트 알림",
                "알림이 잘 도착했어요. 설정한 시간에 매일 알려 드릴게요.");
    }

    @SuppressLint("MissingPermission")
    @SuppressWarnings("deprecation")
    public static void showNotification(Context context, String title, String body) {
        if (!hasNotificationPermission(context)) return;
        ensureChannel(context);
        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;

        Intent launch = new Intent(context, MainActivity.class);
        launch.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) piFlags |= PendingIntent.FLAG_IMMUTABLE;
        PendingIntent contentIntent = PendingIntent.getActivity(
                context, NOTIFICATION_REQUEST_CODE, launch, piFlags);

        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(context, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(context);
        }
        builder.setSmallIcon(R.drawable.ic_launcher_foreground)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setAutoCancel(true)
                .setContentIntent(contentIntent)
                .setCategory(Notification.CATEGORY_REMINDER)
                .setVisibility(Notification.VISIBILITY_PUBLIC);
        nm.notify(NOTIFICATION_ID, builder.build());
    }

    /** 웹앱에 돌려주는 현재 상태 JSON. */
    public static String stateJson(Context context) {
        return String.format(Locale.US,
                "{\"native\":true,\"enabled\":%s,\"hour\":%d,\"minute\":%d,\"permission\":%s,\"sticky\":%s}",
                isEnabled(context) ? "true" : "false",
                getHour(context), getMinute(context),
                hasNotificationPermission(context) ? "true" : "false",
                StickyNotificationHelper.isEnabled(context) ? "true" : "false");
    }

    private static int clampHour(int hour) {
        return (hour < 0 || hour > 23) ? DEFAULT_HOUR : hour;
    }

    private static int clampMinute(int minute) {
        return (minute < 0 || minute > 59) ? DEFAULT_MINUTE : minute;
    }
}
