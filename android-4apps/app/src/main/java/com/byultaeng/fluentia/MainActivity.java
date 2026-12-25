package com.byultaeng.fluentia;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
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
        String appVersion = "4.0";
        try { appVersion = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception ignored) {}
        settings.setUserAgentString(settings.getUserAgentString() + " FluentiaAndroid/" + appVersion);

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
