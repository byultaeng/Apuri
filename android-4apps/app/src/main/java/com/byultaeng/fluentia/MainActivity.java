package com.byultaeng.fluentia;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Fluentia 4종(통합 · EN · JP · TH) 공용 웹뷰 앱.
 *
 * 앱 안에 HTML·데이터를 번들하지 않고, GitHub Pages 웹앱을 실시간으로 불러온다.
 * flavor 별 진입 주소는 build.gradle 의 entry_url 리소스로 정한다.
 *   Fluentia    https://byultaeng.github.io/Apuri/all/
 *   Fluentia EN https://byultaeng.github.io/Apuri/en/
 *   Fluentia JP https://byultaeng.github.io/Apuri/jp/
 *   Fluentia TH https://byultaeng.github.io/Apuri/th/
 * 로딩·오류 화면은 큰 글씨 안내와 다시 시도 버튼으로 보여 준다(가독성).
 */
public class MainActivity extends Activity {

    private static final String APP_HOST = "byultaeng.github.io";
    private static final int REQUEST_POST_NOTIFICATIONS = 5001;

    private WebView webView;
    private LinearLayout overlay;
    private TextView overlayTitle;
    private TextView overlayMessage;
    private ProgressBar overlayProgress;
    private Button retryButton;
    private String entryUrl;
    private boolean pageLoaded;
    private long splashStartMs;
    private static final long SPLASH_MIN_MS = 2000;
    private boolean pendingReminderEnable;
    private boolean pendingTestNotification;
    private boolean pendingStickyEnable;
    private String pendingStickyLevel = "";
    private int pendingStickyDay = 0;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        entryUrl = getString(R.string.entry_url);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#F6F4EE"));

        webView = new WebView(this);
        webView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        root.addView(webView);
        // Android 15(API 35)+ 에서 targetSdk 36 은 화면 가장자리까지 그린다(edge-to-edge).
        // 상태 표시줄·내비게이션 바·노치 영역만큼 루트에 여백을 줘서 웹앱이 가려지지 않게 한다.
        root.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @SuppressWarnings("deprecation")
            @Override
            public WindowInsets onApplyWindowInsets(View v, WindowInsets insets) {
                int left, top, right, bottom;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    android.graphics.Insets bars = insets.getInsets(
                            WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                    left = bars.left;
                    top = bars.top;
                    right = bars.right;
                    bottom = bars.bottom;
                } else {
                    left = insets.getSystemWindowInsetLeft();
                    top = insets.getSystemWindowInsetTop();
                    right = insets.getSystemWindowInsetRight();
                    bottom = insets.getSystemWindowInsetBottom();
                }
                v.setPadding(left, top, right, bottom);
                return insets;
            }
        });
        overlay = buildOverlay();
        root.addView(overlay);
        setContentView(root);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setSupportZoom(false);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        String appVersion = "4.2";
        try { appVersion = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception ignored) {}
        settings.setUserAgentString(settings.getUserAgentString() + " FluentiaAndroid/" + appVersion);

        // 웹앱의 🔔 알림 설정이 네이티브 알림 예약과 상단바 고정 알림을 제어할 수 있도록 브리지를 연결한다.
        webView.addJavascriptInterface(new NativeBridge(), "FluentiaNative");
        ReminderHelper.ensureChannel(this);
        if (ReminderHelper.isEnabled(this)) {
            ReminderHelper.scheduleNext(this);
        }
        StickyNotificationHelper.ensureChannel(this);
        if (StickyNotificationHelper.isEnabled(this)) {
            // 앱을 다시 열었을 때(또는 업데이트 뒤) 켜 둔 상단바 고정 알림을 최신 상태로 다시 표시한다.
            StickyNotificationHelper.show(this);
        }

        CookieManager cookieManager = CookieManager.getInstance();
        cookieManager.setAcceptCookie(true);
        cookieManager.setAcceptThirdPartyCookies(webView, false);

        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                if (!pageLoaded) {
                    showLoading();
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                pageLoaded = true;
                // 스플래시는 최소 약 2초 보여 준 뒤 앱으로 넘어간다.
                long wait = SPLASH_MIN_MS - (System.currentTimeMillis() - splashStartMs);
                if (wait > 0) {
                    overlay.postDelayed(() -> {
                        if (pageLoaded) overlay.setVisibility(View.GONE);
                    }, wait);
                } else {
                    overlay.setVisibility(View.GONE);
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request,
                                        WebResourceError error) {
                if (request != null && request.isForMainFrame()) {
                    showError();
                }
            }

            @SuppressWarnings("deprecation")
            @Override
            public void onReceivedError(WebView view, int errorCode,
                                        String description, String failingUrl) {
                if (failingUrl != null && failingUrl.equals(view.getUrl())) {
                    showError();
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return handleUrl(request.getUrl());
            }

            @SuppressWarnings("deprecation")
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleUrl(Uri.parse(url));
            }
        });

        if (savedInstanceState != null) {
            webView.restoreState(savedInstanceState);
        }
        if (webView.getUrl() == null) {
            showLoading();
            webView.loadUrl(entryUrl);
        }

        // Android 13+ 예측 뒤로가기(predictive back)에서도 웹뷰 뒤로가기가 동작하게 한다.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                    new android.window.OnBackInvokedCallback() {
                        @Override
                        public void onBackInvoked() {
                            if (webView != null && webView.canGoBack()) webView.goBack();
                            else finish();
                        }
                    });
        }
    }

    /** 큰 글씨 로딩·오류 안내 화면. 다시 시도 버튼은 56dp 높이로 크게 둔다. */
    private LinearLayout buildOverlay() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(Color.parseColor("#F6F4EE"));
        int pad = dp(32);
        box.setPadding(pad, pad, pad, pad);
        box.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        ImageView splashIcon = new ImageView(this);
        splashIcon.setImageResource(R.mipmap.ic_launcher);
        splashIcon.setContentDescription(getString(R.string.app_name));
        LinearLayout.LayoutParams iconParams = new LinearLayout.LayoutParams(dp(112), dp(112));
        iconParams.gravity = Gravity.CENTER_HORIZONTAL;
        splashIcon.setLayoutParams(iconParams);
        box.addView(splashIcon);

        overlayTitle = new TextView(this);
        overlayTitle.setText(getString(R.string.app_name));
        overlayTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 28);
        overlayTitle.setTypeface(Typeface.DEFAULT_BOLD);
        overlayTitle.setTextColor(Color.parseColor("#1B1A17"));
        overlayTitle.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        titleParams.topMargin = dp(20);
        overlayTitle.setLayoutParams(titleParams);
        box.addView(overlayTitle);

        overlayProgress = new ProgressBar(this);
        LinearLayout.LayoutParams progressParams = new LinearLayout.LayoutParams(dp(56), dp(56));
        progressParams.topMargin = dp(28);
        progressParams.gravity = Gravity.CENTER_HORIZONTAL;
        overlayProgress.setLayoutParams(progressParams);
        box.addView(overlayProgress);

        overlayMessage = new TextView(this);
        overlayMessage.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        overlayMessage.setTextColor(Color.parseColor("#1B1A17"));
        overlayMessage.setGravity(Gravity.CENTER);
        overlayMessage.setLineSpacing(0, 1.4f);
        LinearLayout.LayoutParams messageParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        messageParams.topMargin = dp(24);
        overlayMessage.setLayoutParams(messageParams);
        box.addView(overlayMessage);

        retryButton = new Button(this);
        retryButton.setText("다시 시도");
        retryButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
        retryButton.setTypeface(Typeface.DEFAULT_BOLD);
        retryButton.setAllCaps(false);
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(56));
        buttonParams.topMargin = dp(28);
        retryButton.setLayoutParams(buttonParams);
        retryButton.setOnClickListener(v -> {
            pageLoaded = false;
            showLoading();
            webView.loadUrl(entryUrl);
        });
        box.addView(retryButton);
        return box;
    }

    private void showLoading() {
        splashStartMs = System.currentTimeMillis();
        overlay.setVisibility(View.VISIBLE);
        overlayProgress.setVisibility(View.VISIBLE);
        retryButton.setVisibility(View.GONE);
        overlayMessage.setText("불러오는 중이에요.\n잠시만 기다려 주세요.");
    }

    private void showError() {
        pageLoaded = false;
        overlay.setVisibility(View.VISIBLE);
        overlayProgress.setVisibility(View.GONE);
        retryButton.setVisibility(View.VISIBLE);
        overlayMessage.setText("인터넷 연결을 확인해 주세요.\n연결한 뒤 다시 시도해 주세요.");
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    /** Fluentia 웹앱 주소는 WebView 안에서 계속 열고, 외부 링크는 기본 브라우저로 연다. */
    private boolean handleUrl(Uri uri) {
        if (uri == null) return false;
        String host = uri.getHost();
        if (host != null && host.equalsIgnoreCase(APP_HOST)) {
            return false;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (Exception e) {
            Toast.makeText(this, "이 링크를 열 수 있는 앱을 찾지 못했어요.", Toast.LENGTH_SHORT).show();
        }
        return true;
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && webView != null && webView.canGoBack()) {
            webView.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQUEST_POST_NOTIFICATIONS) return;
        boolean granted = grantResults.length > 0
                && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        if (granted) {
            if (pendingReminderEnable) {
                ReminderHelper.setEnabled(this, true);
                ReminderHelper.scheduleNext(this);
            }
            if (pendingTestNotification) {
                ReminderHelper.showTestNotification(this);
            }
            if (pendingStickyEnable) {
                StickyNotificationHelper.enable(this, pendingStickyLevel, pendingStickyDay);
            }
        } else if (pendingReminderEnable || pendingStickyEnable) {
            if (pendingReminderEnable) {
                ReminderHelper.setEnabled(this, false);
                ReminderHelper.cancel(this);
            }
            if (pendingStickyEnable) {
                StickyNotificationHelper.setEnabled(this, false);
                StickyNotificationHelper.cancel(this);
            }
            Toast.makeText(this,
                    pendingStickyEnable
                            ? "알림 권한을 허용해야 상단바 고정 알림을 켤 수 있어요."
                            : "알림 권한을 허용해야 학습 알림을 받을 수 있어요.",
                    Toast.LENGTH_LONG).show();
        }
        pendingReminderEnable = false;
        pendingTestNotification = false;
        pendingStickyEnable = false;
        notifyReminderState();
    }

    /** 웹앱에 현재 알림 상태(JSON)를 window.onFluentiaReminderState 로 전달한다. */
    private void notifyReminderState() {
        final String json = ReminderHelper.stateJson(this);
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (webView == null) return;
                String js = "window.onFluentiaReminderState && window.onFluentiaReminderState("
                        + org.json.JSONObject.quote(json) + ")";
                webView.evaluateJavascript(js, null);
            }
        });
    }

    private void openNotificationSettings() {
        try {
            Intent intent;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                intent = new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                intent.putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName());
            } else {
                intent = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                intent.setData(Uri.parse("package:" + getPackageName()));
            }
            startActivity(intent);
        } catch (Exception e) {
            try {
                Intent intent = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                intent.setData(Uri.parse("package:" + getPackageName()));
                startActivity(intent);
            } catch (Exception ignored) {
                Toast.makeText(this, "앱 설정을 열 수 없어요.", Toast.LENGTH_SHORT).show();
            }
        }
    }

    /** 웹앱(JS)에서 호출하는 네이티브 브리지: window.FluentiaNative */
    private final class NativeBridge {
        @JavascriptInterface
        public boolean isNativeApp() {
            return true;
        }

        @JavascriptInterface
        public String getReminderState() {
            return ReminderHelper.stateJson(MainActivity.this);
        }

        @JavascriptInterface
        public boolean setReminder(final boolean enabled, final int hour, final int minute) {
            final MainActivity activity = MainActivity.this;
            ReminderHelper.setTime(activity, hour, minute);
            if (!enabled) {
                ReminderHelper.setEnabled(activity, false);
                ReminderHelper.cancel(activity);
                notifyReminderState();
                return true;
            }
            if (ReminderHelper.hasNotificationPermission(activity)) {
                ReminderHelper.setEnabled(activity, true);
                ReminderHelper.scheduleNext(activity);
                notifyReminderState();
                return true;
            }
            // Android 13+: 사용자가 스위치를 켤 때만 권한을 묻는다(앱 실행 시 자동 팝업 없음).
            pendingReminderEnable = true;
            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        activity.requestPermissions(
                                new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                                REQUEST_POST_NOTIFICATIONS);
                    }
                }
            });
            return false;
        }

        @JavascriptInterface
        public void sendTestNotification() {
            final MainActivity activity = MainActivity.this;
            if (ReminderHelper.hasNotificationPermission(activity)) {
                ReminderHelper.showTestNotification(activity);
                return;
            }
            pendingTestNotification = true;
            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        activity.requestPermissions(
                                new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                                REQUEST_POST_NOTIFICATIONS);
                    }
                }
            });
        }

        @JavascriptInterface
        public void openAppNotificationSettings() {
            final MainActivity activity = MainActivity.this;
            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    activity.openNotificationSettings();
                }
            });
        }

        /** 상단바 고정 알림 켜기. 권한이 없으면 요청하고, 허용되면 onRequestPermissionsResult 에서 켠다. */
        @JavascriptInterface
        public boolean enableStickyNotification(final String level, final int day) {
            final MainActivity activity = MainActivity.this;
            StickyNotificationHelper.setInfo(activity, level, day);
            if (ReminderHelper.hasNotificationPermission(activity)) {
                StickyNotificationHelper.enable(activity, level, day);
                notifyReminderState();
                return true;
            }
            // Android 13+: 사용자가 스위치를 켤 때만 권한을 묻는다(앱 실행 시 자동 팝업 없음).
            pendingStickyEnable = true;
            pendingStickyLevel = level == null ? "" : level;
            pendingStickyDay = day;
            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        activity.requestPermissions(
                                new String[]{android.Manifest.permission.POST_NOTIFICATIONS},
                                REQUEST_POST_NOTIFICATIONS);
                    }
                }
            });
            return false;
        }

        /** 상단바 고정 알림 끄기 — 즉시 알림을 취소한다. */
        @JavascriptInterface
        public void disableStickyNotification() {
            StickyNotificationHelper.disable(MainActivity.this);
            notifyReminderState();
        }

        /** 현재 선택한 레벨·Day 로 상단바 고정 알림 내용을 갱신한다(켜져 있을 때만 다시 그림). */
        @JavascriptInterface
        public void updateStickyNotification(final String level, final int day) {
            StickyNotificationHelper.update(MainActivity.this, level, day);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (webView != null) {
            webView.saveState(outState);
        }
    }

    @Override
    protected void onPause() {
        if (webView != null) webView.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) webView.onResume();
        if (pageLoaded) notifyReminderState();
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.loadUrl("about:blank");
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
