package com.autosarch.mobile;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.ViewGroup;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final String PREFERENCES = "autosarch_settings";
    private static final String SERVER_URL_KEY = "server_url";
    private static final int PAGE_BACKGROUND = Color.rgb(16, 21, 34);
    private static final int TEXT_COLOR = Color.rgb(243, 245, 250);
    private static final int ACCENT_COLOR = Color.rgb(158, 232, 112);

    private WebView webView;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(PAGE_BACKGROUND);
        getWindow().setNavigationBarColor(PAGE_BACKGROUND);
        getWindow().getDecorView().setSystemUiVisibility(0);

        String savedUrl = preferences().getString(SERVER_URL_KEY, "");
        if (savedUrl.isEmpty()) {
            String defaultUrl = normalizeServerUrl(BuildConfig.DEFAULT_SERVER_URL);
            if (defaultUrl != null) {
                savedUrl = defaultUrl;
                preferences().edit().putString(SERVER_URL_KEY, savedUrl).apply();
            }
        }
        if (savedUrl.isEmpty()) {
            showServerSetup("");
        } else {
            showApp(savedUrl);
        }
    }

    private SharedPreferences preferences() {
        return getSharedPreferences(PREFERENCES, MODE_PRIVATE);
    }

    private void showServerSetup(String currentUrl) {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(dp(24), dp(40), dp(24), dp(24));
        layout.setBackgroundColor(PAGE_BACKGROUND);
        layout.setFitsSystemWindows(true);

        TextView title = new TextView(this);
        title.setText("AUTOSARCH");
        title.setTextColor(ACCENT_COLOR);
        title.setTextSize(24);
        title.setPadding(0, 0, 0, dp(12));
        layout.addView(title);

        TextView instructions = new TextView(this);
        instructions.setText("Enter an HTTPS server address, or your computer's HTTP address on the same Wi-Fi.");
        instructions.setTextColor(TEXT_COLOR);
        instructions.setTextSize(16);
        instructions.setPadding(0, 0, 0, dp(20));
        layout.addView(instructions);

        EditText urlInput = new EditText(this);
        urlInput.setSingleLine(true);
        urlInput.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_VARIATION_URI);
        urlInput.setHint("http://192.168.1.10:8000");
        urlInput.setText(currentUrl);
        urlInput.setTextColor(TEXT_COLOR);
        urlInput.setHintTextColor(Color.LTGRAY);
        layout.addView(urlInput, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52)));

        TextView error = new TextView(this);
        error.setTextColor(Color.rgb(255, 154, 154));
        error.setPadding(0, dp(8), 0, dp(8));
        layout.addView(error);

        Button saveButton = new Button(this);
        saveButton.setText("Connect");
        saveButton.setTextColor(PAGE_BACKGROUND);
        saveButton.setBackgroundTintList(android.content.res.ColorStateList.valueOf(ACCENT_COLOR));
        layout.addView(saveButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52)));

        saveButton.setOnClickListener(view -> {
            String url = normalizeServerUrl(urlInput.getText().toString());
            if (url == null) {
                error.setText("Use an HTTPS address or a private Wi-Fi IPv4 address, for example http://192.168.1.10:8000");
                return;
            }
            preferences().edit().putString(SERVER_URL_KEY, url).apply();
            showApp(url);
        });

        setContentView(layout);
    }

    private String normalizeServerUrl(String input) {
        String value = input.trim();
        Uri uri = Uri.parse(value);
        String scheme = uri.getScheme();
        String host = uri.getHost();
        boolean secureServer = "https".equalsIgnoreCase(scheme);
        boolean localWifiServer = "http".equalsIgnoreCase(scheme)
                && host != null && isPrivateIpv4Address(host);
        if ((!secureServer && !localWifiServer)
                || host == null
                || uri.getUserInfo() != null
                || (uri.getPath() != null && !uri.getPath().isEmpty() && !"/".equals(uri.getPath()))
                || uri.getQuery() != null
                || uri.getFragment() != null) {
            return null;
        }
        return value.endsWith("/") ? value.substring(0, value.length() - 1) : value;
    }

    private boolean isPrivateIpv4Address(String host) {
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) {
            return false;
        }
        int[] octets = new int[4];
        for (int index = 0; index < parts.length; index++) {
            try {
                octets[index] = Integer.parseInt(parts[index]);
            } catch (NumberFormatException exception) {
                return false;
            }
            if (octets[index] < 0 || octets[index] > 255
                    || !Integer.toString(octets[index]).equals(parts[index])) {
                return false;
            }
        }
        return octets[0] == 10
                || (octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31)
                || (octets[0] == 192 && octets[1] == 168)
                || (octets[0] == 169 && octets[1] == 254);
    }

    private void showApp(String serverUrl) {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(PAGE_BACKGROUND);
        layout.setFitsSystemWindows(true);

        Button serverButton = new Button(this);
        serverButton.setText("AUTOSARCH  ·  Change server");
        serverButton.setTextColor(ACCENT_COLOR);
        serverButton.setBackgroundTintList(
                android.content.res.ColorStateList.valueOf(PAGE_BACKGROUND));
        serverButton.setOnClickListener(view -> showServerSetup(serverUrl));
        layout.addView(serverButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52)));

        webView = new WebView(this);
        webView.setBackgroundColor(PAGE_BACKGROUND);
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        webView.getSettings().setMixedContentMode(
                android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return handleNavigation(request.getUrl().toString(), serverUrl);
            }

            @Override
            @SuppressWarnings("deprecation")
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                return handleNavigation(url, serverUrl);
            }

        });
        layout.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(layout);
        webView.loadUrl(serverUrl);
    }

    private boolean handleNavigation(String targetUrl, String serverUrl) {
        Uri target = Uri.parse(targetUrl);
        Uri server = Uri.parse(serverUrl);
        if (target.getScheme() == null) {
            return true;
        }
        if (target.getScheme().equalsIgnoreCase(server.getScheme())
                && target.getHost() != null
                && target.getHost().equalsIgnoreCase(server.getHost())
                && target.getPort() == server.getPort()) {
            return false;
        }
        if ("http".equalsIgnoreCase(target.getScheme())
                || "https".equalsIgnoreCase(target.getScheme())) {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, target));
            } catch (ActivityNotFoundException exception) {
                Toast.makeText(this, "No browser is available to open this link.",
                        Toast.LENGTH_LONG).show();
            }
        }
        return true;
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
