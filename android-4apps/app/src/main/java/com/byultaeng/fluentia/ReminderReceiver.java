package com.byultaeng.fluentia;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 매일 학습 알림을 표시하고 다음 날 같은 시각(+1일)으로 자동 재예약한다. */
public class ReminderReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !ReminderHelper.ACTION_STUDY_REMINDER.equals(intent.getAction())) return;
        if (!ReminderHelper.isEnabled(context)) return;
        ReminderHelper.showNotification(
                context,
                ReminderHelper.reminderTitle(context),
                ReminderHelper.reminderBody());
        ReminderHelper.scheduleNextDay(context);
    }
}
