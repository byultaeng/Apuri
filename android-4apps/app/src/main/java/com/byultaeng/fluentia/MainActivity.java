package com.byultaeng.fluentia;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Fluentia 4종(통합 · EN · JP · TH) 공용 웹뷰 앱.
 *
 * 앱 안에 번들한 assets(HTML · JSON · mp3)를 100% 로컬에서 연다.
 * WebViewAssetLoader 없이 shouldInterceptRequest 로
 * https://appassets.androidplatform.net/assets/<entry_path> 요청을 assets/ 에서 직접 응답한다.
 * (오디오 재생을 위해 HTTP Range 요청도 처리한다.)
 */
public class MainActivity extends Activity {

    private static final String ASSET_HOST = "appassets.androidplatform.net";
    private static final String ASSET_PREFIX = "/assets/";
    private static final String START_URL = "https://" + ASSET_HOST + ASSET_PREFIX;

    private WebView webView;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#F6F4EE"));

        webView = new WebView(this);
        webView.setLayoutParams(new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        root.addView(webView);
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
        settings.setUserAgentString(settings.getUserAgentString() + " FluentiaAndroid/2.0");

        CookieManager cookieManager = CookieManager.getInstance();
        cookieManager.setAcceptCookie(true);
        cookieManager.setAcceptThirdPartyCookies(webView, false);

        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (uri != null && ASSET_HOST.equalsIgnoreCase(uri.getHost())) {
                    return serveAsset(uri, request.getRequestHeaders());
                }
                return null;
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
            webView.loadUrl(START_URL + getString(R.string.entry_path));
        }
    }

    /** 앱 안 assets/ 에서 파일을 읽어 응답한다. 없으면 404. 오디오용 Range 요청도 처리한다. */
    private WebResourceResponse serveAsset(Uri uri, Map<String, String> requestHeaders) {
        String path = uri.getPath();
        if (path == null || !path.startsWith(ASSET_PREFIX)) {
            return textResponse(404, "Not Found");
        }
        String rel = path.substring(ASSET_PREFIX.length());
        if (rel.isEmpty() || rel.endsWith("/")) {
            rel = rel + "index.html";
        }
        // 경로 이탈 방지
        if (rel.startsWith("/") || rel.contains("..")) {
            return textResponse(404, "Not Found");
        }

        byte[] data;
        try {
            AssetManager assets = getAssets();
            InputStream in = assets.open(rel);
            data = readAll(in);
            in.close();
        } catch (IOException e) {
            return textResponse(404, "Not Found");
        }

        String mime = mimeFor(rel);
        String encoding = isTextMime(mime) ? "utf-8" : null;
        int total = data.length;

        Map<String, String> headers = new HashMap<>();
        headers.put("Accept-Ranges", "bytes");

        String rangeHeader = null;
        if (requestHeaders != null) {
            for (Map.Entry<String, String> e : requestHeaders.entrySet()) {
                if ("range".equalsIgnoreCase(e.getKey())) {
                    rangeHeader = e.getValue();
                    break;
                }
            }
        }

        int start = 0;
        int end = total - 1;
        boolean partial = false;
        if (rangeHeader != null && rangeHeader.toLowerCase(Locale.US).startsWith("bytes=")) {
            String spec = rangeHeader.substring(6).split(",")[0].trim();
            int dash = spec.indexOf('-');
            if (dash >= 0) {
                String a = spec.substring(0, dash).trim();
                String b = spec.substring(dash + 1).trim();
                try {
                    if (a.isEmpty()) {
                        // bytes=-N : 끝에서 N바이트
                        long suffix = Long.parseLong(b);
                        if (suffix > 0) {
                            start = (int) Math.max(0, total - suffix);
                            end = total - 1;
                            partial = true;
                        }
                    } else {
                        long s = Long.parseLong(a);
                        long e = b.isEmpty() ? (total - 1) : Long.parseLong(b);
                        if (s >= 0 && s < total) {
                            start = (int) s;
                            end = (int) Math.min(e, total - 1);
                            if (end >= start) partial = true;
                        }
                    }
                } catch (NumberFormatException ignored) {
                }
            }
            if (!partial && total > 0) {
                headers.put("Content-Range", "bytes */" + total);
                return new WebResourceResponse(mime, encoding, 416, "Range Not Satisfiable",
                        headers, new ByteArrayInputStream(new byte[0]));
            }
        }

        int length = end - start + 1;
        headers.put("Content-Length", String.valueOf(length));
        if (partial) {
            headers.put("Content-Range", "bytes " + start + "-" + end + "/" + total);
            return new WebResourceResponse(mime, encoding, 206, "Partial Content",
                    headers, new ByteArrayInputStream(data, start, length));
        }
        return new WebResourceResponse(mime, encoding, 200, "OK",
                headers, new ByteArrayInputStream(data, 0, Math.max(total, 0)));
    }

    private static WebResourceResponse textResponse(int status, String reason) {
        return new WebResourceResponse("text/plain", "utf-8", status, reason,
                new HashMap<String, String>(), new ByteArrayInputStream(new byte[0]));
    }

    private static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
        }
        return out.toByteArray();
    }

    private static String mimeFor(String name) {
        String lower = name.toLowerCase(Locale.US);
        if (lower.endsWith(".html") || lower.endsWith(".htm")) return "text/html";
        if (lower.endsWith(".js") || lower.endsWith(".mjs")) return "application/javascript";
        if (lower.endsWith(".json")) return "application/json";
        if (lower.endsWith(".css")) return "text/css";
        if (lower.endsWith(".mp3")) return "audio/mpeg";
        if (lower.endsWith(".png")) return "image/png";
        if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
        if (lower.endsWith(".svg")) return "image/svg+xml";
        if (lower.endsWith(".ico")) return "image/x-icon";
        if (lower.endsWith(".woff2")) return "font/woff2";
        if (lower.endsWith(".txt")) return "text/plain";
        return "application/octet-stream";
    }

    private static boolean isTextMime(String mime) {
        return mime.startsWith("text/") || mime.equals("application/json")
                || mime.equals("application/javascript") || mime.equals("image/svg+xml");
    }

    /** 앱 안 페이지는 WebView 안에서 계속 열고, 외부 링크는 기본 브라우저로 연다. */
    private boolean handleUrl(Uri uri) {
        if (uri == null) return false;
        String host = uri.getHost();
        if (host != null && host.equalsIgnoreCase(ASSET_HOST)) {
            return false;
        }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (Exception ignored) {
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
