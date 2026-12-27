package com.byultaeng.fluentia;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 재부팅·앱 업데이트 뒤에 켜져 있는 학습 알림을 다시 예약하고, 켜 둔 상단바 고정 알림을 다시 표시한다. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(action)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            if (ReminderHelper.isEnabled(context)) {
                ReminderHelper.scheduleNext(context);
            }
            if (StickyNotificationHelper.isEnabled(context)) {
                StickyNotificationHelper.show(context);
            }
        }
    }
}
