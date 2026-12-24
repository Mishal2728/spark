package app.spark.review;

import android.app.Activity;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.FrameLayout;
import android.net.Uri;
import android.content.Intent;
import android.content.ActivityNotFoundException;
import org.json.JSONObject;
import java.io.*;
import java.util.*;

public final class MainActivity extends Activity {
    private static final String ORIGIN = "https://appassets.androidplatform.net";
    private static final int PICK = 42;
    private final Map<String,String> routes = new HashMap<>();
    private WebView web;
    private ValueCallback<Uri[]> selection;

    private boolean internal(Uri uri) {
        return "https".equals(uri.getScheme()) && "appassets.androidplatform.net".equals(uri.getEncodedAuthority());
    }
    private WebResourceResponse asset(Uri uri) {
        if (internal(uri)) {
            String path = uri.getEncodedPath();
            String name = routes.get(uri.getEncodedQuery() == null ? path : path + "?" + uri.getEncodedQuery());
            if (name == null) name = routes.get(path);
            if (path.startsWith("/static/") && path.matches("/static/[a-zA-Z0-9_./-]+") && !path.contains(".."))
                name = path.substring(1);
            if (name != null) {
                String type = name.endsWith(".css") ? "text/css" : name.endsWith(".js") ? "application/javascript" :
                    name.endsWith(".svg") ? "image/svg+xml" : name.endsWith(".png") ? "image/png" :
                    name.endsWith(".woff2") ? "font/woff2" : "text/html";
                try {
                    return new WebResourceResponse(type, type.startsWith("text/") ? "UTF-8" : null, getAssets().open(name));
                } catch (IOException ignored) {}
            }
        }
        return new WebResourceResponse("text/plain","UTF-8",404,"Unavailable",null,new ByteArrayInputStream(new byte[0]));
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(getAssets().open("routes.json"), "UTF-8"))) {
            StringBuilder json = new StringBuilder();
            String line;
            while ((line=reader.readLine())!=null) json.append(line);
            JSONObject data = new JSONObject(json.toString());
            for (Iterator<String> keys=data.keys(); keys.hasNext();) {
                String k=keys.next();
                routes.put(k,data.getString(k));
            }
        } catch (Exception e) { throw new IllegalStateException(e); }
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
        setContentView(root);
        WebSettings prefs = web.getSettings();
        prefs.setJavaScriptEnabled(true);
        prefs.setDomStorageEnabled(true);
        prefs.setAllowFileAccess(false);
        prefs.setAllowContentAccess(false);
        prefs.setBlockNetworkLoads(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return !internal(req.getUrl());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                return asset(req.getUrl());
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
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
        if (saved == null || web.restoreState(saved) == null) web.loadUrl(ORIGIN+"/");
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
        web.evaluateJavascript("(function(){let d=document.querySelector('dialog[open],.account-menu[open]');if(!d)return false; if(d.close)d.close();else d.open=false;return true})()", result -> {
            if (!"true".equals(result)) {
                if (web.canGoBack()) web.goBack(); else finish();
            }
        });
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
