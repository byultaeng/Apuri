package com.byultaeng.fluentia;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** 상단바 고정 알림 안의 '끄기' 버튼을 눌렀을 때 고정 알림을 끄고 설정을 저장한다. */
public class StickyNotificationReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        if (StickyNotificationHelper.ACTION_STICKY_OFF.equals(intent.getAction())) {
            StickyNotificationHelper.disable(context);
        }
    }
}
