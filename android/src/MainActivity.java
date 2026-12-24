package app.spark.community;

import android.app.Activity;
import android.content.Intent;
import android.content.ActivityNotFoundException;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.util.ArrayList;

public final class MainActivity extends Activity {
    private static final String HOME = "https://localhost:18443/";
    private static final int PICK = 42;
    private WebView web;
    private LinearLayout offline;
    private ProgressBar progress;
    private ValueCallback<Uri[]> selection;
    private String retryUrl = HOME;

    private static boolean internal(Uri url) {
        return "https".equals(url.getScheme()) && "localhost:18443".equals(url.getEncodedAuthority());
    }

    private int dp(int pixels) {
        return Math.round(pixels * getResources().getDisplayMetrics().density);
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        FrameLayout root = new FrameLayout(this);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        web = new WebView(this);
        root.addView(web);
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        root.addView(progress, new FrameLayout.LayoutParams(-1, dp(3), Gravity.TOP));
        offline = new LinearLayout(this);
        offline.setOrientation(LinearLayout.VERTICAL);
        offline.setBackgroundColor(Color.WHITE);
        offline.setGravity(Gravity.CENTER);
        offline.setPadding(dp(30), dp(20), dp(30), dp(20));
        ImageView icon = new ImageView(this);
        icon.setImageDrawable(getApplicationInfo().loadIcon(getPackageManager()));
        offline.addView(icon, dp(80), dp(80));
        TextView heading = new TextView(this);
        heading.setText("Connect to Spark");
        heading.setTextSize(26);
        heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        heading.setTextColor(0xff191a17);
        heading.setPadding(0, dp(20), 0, dp(8));
        offline.addView(heading);
        TextView message = new TextView(this);
        message.setText("Connect your phone to your Mac with USB. Open Connect Spark.command on your Mac, then try again.");
        message.setTextSize(17);
        message.setGravity(Gravity.CENTER);
        message.setTextColor(0xff53544f);
        message.setPadding(0, 0, 0, dp(18));
        offline.addView(message, Math.min(dp(355), getResources().getDisplayMetrics().widthPixels - dp(60)), -2);
        Button retry = new Button(this);
        retry.setText("Try again");
        retry.setAllCaps(false);
        retry.setTextColor(Color.WHITE);
        retry.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xff293dc5));
        retry.setOnClickListener(v -> load());
        offline.addView(retry, dp(170), dp(56));
        offline.setVisibility(View.GONE);
        root.addView(offline);
        setContentView(root);

        WebSettings prefs = web.getSettings();
        prefs.setJavaScriptEnabled(true);
        prefs.setDomStorageEnabled(true);
        prefs.setAllowFileAccess(false);
        prefs.setAllowContentAccess(false);
        prefs.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri uri = req.getUrl();
                if (internal(uri)) return false;
                if (req.isForMainFrame() && ("https".equals(uri.getScheme()) || "http".equals(uri.getScheme()))) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
                    } catch (ActivityNotFoundException e) {
                        Toast.makeText(MainActivity.this, "No browser available", Toast.LENGTH_SHORT).show();
                    }
                }
                return true;
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError error) {
                if (req.isForMainFrame()) disconnected(req);
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest req, WebResourceResponse error) {
                if (req.isForMainFrame() && error.getStatusCode() == 502) disconnected(req);
            }
            @Override public void onPageFinished(WebView view, String url) {
                CookieManager.getInstance().flush();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView view, int percent) {
                progress.setProgress(percent);
                progress.setVisibility(percent == 100 ? View.GONE : View.VISIBLE);
            }
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (selection != null) selection.onReceiveValue(null);
                selection = callback;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("image/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try { startActivityForResult(intent, PICK); }
                catch (ActivityNotFoundException e) { selection = null; callback.onReceiveValue(null); }
                return true;
            }
        });
        if (saved == null || web.restoreState(saved) == null) load();
    }

    private void disconnected(WebResourceRequest req) {
        retryUrl = internal(req.getUrl()) && "GET".equals(req.getMethod()) ? req.getUrl().toString() : HOME;
        offline.setVisibility(View.VISIBLE);
    }
    private void load() {
        offline.setVisibility(View.GONE);
        web.loadUrl(retryUrl);
    }
    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != PICK || selection == null) return;
        ArrayList<Uri> files = new ArrayList<>();
        if (result == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                for (int i=0; i<data.getClipData().getItemCount(); i++) files.add(data.getClipData().getItemAt(i).getUri());
            } else if (data.getData()!=null) files.add(data.getData());
        }
        files.removeIf(uri -> uri == null || !"content".equals(uri.getScheme()));
        selection.onReceiveValue(files.isEmpty() ? null : files.toArray(new Uri[0]));
        selection = null;
    }
    @Override public void onBackPressed() {
        if (web.canGoBack()) {
            offline.setVisibility(View.GONE);
            web.goBack();
        } else super.onBackPressed();
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        web.saveState(state);
    }
    @Override protected void onDestroy() {
        if (selection != null) selection.onReceiveValue(null);
        web.destroy();
        super.onDestroy();
    }
}
