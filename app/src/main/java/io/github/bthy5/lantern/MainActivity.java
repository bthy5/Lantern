package io.github.bthy5.lantern;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.UiModeManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.speech.RecognizerIntent;
import android.util.Log;
import android.view.KeyEvent;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import java.util.ArrayList;
import org.json.JSONObject;

/** One window that shows Lantern's screens (assets/web) and does for them what only Android can. */
public class MainActivity extends Activity {
    private static final int VOICE = 1, BACKGROUND = Color.rgb(16, 25, 28), DEEP = Color.rgb(11, 18, 20);
    static volatile MainActivity showing;
    private WebView web;
    private boolean tv, ready;
    private volatile boolean typing;
    private String later;
    private int wanted, low, cut;       // how far Android's gesture line reaches up and a camera reaches down, in the screens' own pixels

    @SuppressLint("SetJavaScriptEnabled")
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        UiModeManager ui = getSystemService(UiModeManager.class);
        tv = ui != null && ui.getCurrentModeType() == Configuration.UI_MODE_TYPE_TELEVISION || getPackageManager().hasSystemFeature(PackageManager.FEATURE_LEANBACK) || "tv".equals(getIntent().getStringExtra("look"));
        wanted = getIntent().getIntExtra("title", 0);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BACKGROUND);
        web = new WebView(this);
        web.setBackgroundColor(BACKGROUND);
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        root.setOnApplyWindowInsetsListener((v, in) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                // only a camera at the side, the keyboard and Android's three buttons take room. The rest lies over the screens, which know where
                Insets i = in.getInsets(WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                Insets tap = in.getInsets(WindowInsets.Type.tappableElement()), nav = in.getInsets(WindowInsets.Type.navigationBars());
                boolean buttons = tap.bottom > 0 && nav.bottom > 0, open = in.isVisible(WindowInsets.Type.ime());
                float d = getResources().getDisplayMetrics().density;
                cut = Math.round(i.top / d);
                v.setPadding(Math.max(i.left, nav.left), 0, Math.max(i.right, nav.right), Math.max(i.bottom, buttons ? nav.bottom : 0));
                v.setBackgroundColor(buttons ? DEEP : BACKGROUND);
                low = buttons || open ? 0 : Math.round(nav.bottom / d);
                fit();
                return WindowInsets.CONSUMED;       // or the screens would leave the same room again
            }
            return in;
        });
        setContentView(root);
        if (Build.VERSION.SDK_INT >= 28) getWindow().getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().setNavigationBarColor(Color.TRANSPARENT);
            getWindow().setNavigationBarContrastEnforced(false);
        }
        whole();
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setTextZoom(tv ? 100 : Math.min(125, s.getTextZoom()));
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        web.setVerticalScrollBarEnabled(false);
        web.addJavascriptInterface(new Bridge(), "LanternNative");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return true; }     // the screens never go anywhere else
            @Override public void onPageFinished(WebView v, String url) {
                ready = true;
                fit();
                v.requestFocus();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onConsoleMessage(ConsoleMessage m) {
                Log.i("Lantern", m.message() + " (" + m.lineNumber() + ")");
                return true;
            }
        });
        web.loadUrl("file:///android_asset/web/index.html");
        Alerts.plan(this);
    }

    /** The whole screen, without the clock and battery. Swiping down shows them for a moment. */
    private void whole() {
        if (tv) return;
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = getWindow().getInsetsController();
            if (c == null) return;
            c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            c.hide(WindowInsets.Type.statusBars());
        } else getWindow().addFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN);
    }

    @Override public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has) whole();
    }

    private void fit() { js("var s=document.documentElement.style;s.setProperty('--low','" + low + "px');s.setProperty('--cut','" + cut + "px')"); }

    private void js(String code) {
        runOnUiThread(() -> { if (web != null && ready) web.evaluateJavascript(code, null); });
    }

    void noted(String name, int episode) {
        js("window.__noted&&__noted(" + JSONObject.quote(name) + "," + episode + ")");
    }

    void failed(String why) { js("window.__failed&&__failed(" + JSONObject.quote(why) + ")"); }

    // ----- coming and going -----
    @Override protected void onResume() {
        super.onResume();
        showing = this;
        web.onResume();
        js("window.__resume&&__resume()");
        Updater.carryOn(this);
    }

    @Override protected void onPause() {
        showing = null;
        super.onPause();
    }

    @Override protected void onStop() {
        super.onStop();
        String path = later;
        later = null;
        if (path != null) Core.POOL.execute(() -> Updater.install(getApplicationContext(), path));
    }

    @Override protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        int id = i.getIntExtra("title", 0);
        if (id > 0) js("window.lantern&&void lantern.open(" + id + ")");
    }

    @Override protected void onDestroy() {
        ready = false;
        WebView old = web;
        web = null;
        if (old != null) old.destroy();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (!ready) { super.onBackPressed(); return; }
        web.evaluateJavascript("window.__back?__back():false", r -> { if (!"true".equals(r)) moveTaskToBack(true); });
    }

    // ----- the remote -----
    private static String name(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_UP: return "up";
            case KeyEvent.KEYCODE_DPAD_DOWN: return "down";
            case KeyEvent.KEYCODE_DPAD_LEFT: return "left";
            case KeyEvent.KEYCODE_DPAD_RIGHT: return "right";
            case KeyEvent.KEYCODE_DPAD_CENTER: case KeyEvent.KEYCODE_ENTER: case KeyEvent.KEYCODE_NUMPAD_ENTER: case KeyEvent.KEYCODE_BUTTON_A: return "ok";
            case KeyEvent.KEYCODE_MENU: return "menu";
            default: return null;
        }
    }

    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        String n = tv && ready ? name(e.getKeyCode()) : null;
        if (n == null || typing && !n.equals("up") && !n.equals("down")) return super.dispatchKeyEvent(e);
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN;
        js("window.__key&&__key('" + n + "'," + down + "," + (e.getRepeatCount() > 0) + ")");
        return true;
    }

    // ----- voice -----
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        ArrayList<String> said = request == VOICE && result == RESULT_OK && data != null ? data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS) : null;
        if (said != null && !said.isEmpty()) js("window.__voice&&__voice(" + JSONObject.quote(said.get(0)) + ")");
    }

    private boolean go(Intent i) {
        try {
            startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return true;
        } catch (ActivityNotFoundException | SecurityException e) {
            return false;
        }
    }

    /** What the screens may ask of Android. Called on a thread of the WebView's own. */
    private final class Bridge {
        @JavascriptInterface public void call(int id, String method, String args) {
            Core.POOL.execute(() -> {
                String r = Core.call(MainActivity.this, method, args);
                js("__done(" + id + "," + JSONObject.quote(r) + ")");
                if (wanted > 0 && method.equals("page")) {
                    js("void lantern.open(" + wanted + ")");
                    wanted = 0;
                }
            });
        }

        @JavascriptInterface public boolean isTv() { return tv; }

        @JavascriptInterface public void typing(boolean on) { typing = on; }

        /** "app", "browser", or an empty string when nothing here can open it. */
        @JavascriptInterface public String open(String url, String site) {
            Uri u = Uri.parse(url);
            if (!"https".equals(u.getScheme()) && !"http".equals(u.getScheme())) return "";
            Intent view = new Intent(Intent.ACTION_VIEW, u);
            String pkg = Apps.find(MainActivity.this, site);
            if (pkg != null) {
                if (go(new Intent(view).setPackage(pkg))) return "app";
                Intent home = Apps.launcher(MainActivity.this, pkg);        // it has no page for this title: at least open it
                if (home != null && go(home)) return "app";
            }
            return go(view) ? "browser" : "";
        }

        @JavascriptInterface public boolean hasApp(String site) { return Apps.find(MainActivity.this, site) != null; }

        @JavascriptInterface public boolean hasKodi() { return Apps.launcher(MainActivity.this, Apps.KODI) != null; }

        @JavascriptInterface public boolean openKodi() {
            Intent i = Apps.launcher(MainActivity.this, Apps.KODI);
            return i != null && go(i);
        }

        @JavascriptInterface public void voice() {
            runOnUiThread(() -> {
                try {
                    startActivityForResult(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                            .putExtra(RecognizerIntent.EXTRA_PROMPT, "A title, a nickname, or what it is about"), VOICE);
                } catch (ActivityNotFoundException | SecurityException e) {
                    js("lantern.toast('This device has no voice search')");
                }
            });
        }

        @JavascriptInterface public boolean canSee() { return Watcher.allowed(MainActivity.this); }

        @JavascriptInterface public boolean askToSee() { return go(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)); }

        @JavascriptInterface public void askAlerts() {
            if (Build.VERSION.SDK_INT >= 33) runOnUiThread(() -> requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 2));
        }

        @JavascriptInterface public boolean quiet() { return Updater.quiet(MainActivity.this); }

        @JavascriptInterface public void install(String path) { runOnUiThread(() -> Updater.start(MainActivity.this, path)); }

        @JavascriptInterface public void installLater(String path) { later = path; }
    }
}
