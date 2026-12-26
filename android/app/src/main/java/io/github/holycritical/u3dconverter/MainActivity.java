package io.github.holycritical.u3dconverter;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONArray;

import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Shows the converter's own web page, served by Python inside this app, and
 * does what a page cannot do on Android: open a folder and save a file.
 */
public class MainActivity extends Activity {

    private static final int FOLDER = 1;
    private static final int FILE = 2;
    private static final int SAVE = 3;

    // Android 7 opens a zip like a folder when it is tapped. Holding it selects
    // it instead, but only where several files may be picked.
    private static final boolean HOLD_TO_PICK = Build.VERSION.SDK_INT < 26;

    // Starting Python and copying packs both take a while.
    private static final ExecutorService BACKGROUND = Executors.newSingleThreadExecutor();

    private WebView web;
    private TextView status;
    private String saving;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        saving = state == null ? null : state.getString("saving");

        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.background));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.addJavascriptInterface(new Bridge(), "u3dApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return true; // the page never leaves itself
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                status.setVisibility(TextView.GONE);
            }
        });

        status = new TextView(this);
        status.setText(R.string.starting);
        status.setTextColor(getColor(R.color.dim));
        status.setTextSize(16);
        status.setPadding(48, 48, 48, 48);
        status.setTextIsSelectable(true);

        FrameLayout root = new FrameLayout(this);
        root.setFitsSystemWindows(true);
        root.addView(web);
        root.addView(status, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        setContentView(root);

        BACKGROUND.execute(this::startPython);
    }

    private void startPython() {
        try {
            if (!Python.isStarted()) {
                Python.start(new AndroidPlatform(getApplicationContext()));
            }
            String url = shell().callAttr("start", new File(getFilesDir(), "jobs").getPath()).toString();
            String key = shell().get("KEY").toString();
            runOnUiThread(() -> {
                // Other apps can reach this address too, but do not have the key.
                CookieManager.getInstance().setCookie(url, "key=" + key + "; HttpOnly; SameSite=Strict");
                web.loadUrl(url);
            });
        } catch (Throwable broken) {
            runOnUiThread(() -> status.setText("The converter could not start.\n\n" + broken));
        }
    }

    private static PyObject shell() {
        return Python.getInstance().getModule("shell");
    }

    /** What the page can ask the app to do. */
    private final class Bridge {
        @JavascriptInterface
        public void pickFolder() {
            ask(FOLDER, new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                    // Android 7 hides the phone's own storage without this.
                    .putExtra("android.content.extra.SHOW_ADVANCED", true));
        }

        @JavascriptInterface
        public void pickFile() {
            ask(FILE, new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .putExtra("android.content.extra.SHOW_ADVANCED", true)
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, HOLD_TO_PICK));
            if (HOLD_TO_PICK) {
                toast(getString(R.string.hold));
            }
        }

        @JavascriptInterface
        public void save(String job, String filename) {
            saving = job;
            ask(SAVE, new Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip")
                    .putExtra(Intent.EXTRA_TITLE, filename)
                    .putExtra("android.content.extra.SHOW_ADVANCED", true));
        }
    }

    private void ask(int what, Intent intent) {
        runOnUiThread(() -> {
            try {
                startActivityForResult(intent, what);
            } catch (ActivityNotFoundException none) {
                tell("failed", "This device has no file picker.");
            }
        });
    }

    @Override
    protected void onActivityResult(int what, int result, Intent data) {
        super.onActivityResult(what, result, data);
        if (result != RESULT_OK || data == null) {
            return;
        }
        ClipData several = data.getData() == null ? data.getClipData() : null;
        if (several != null && several.getItemCount() > 1) {
            tell("say", "Choose one file at a time. To convert several, choose their folder.");
            return;
        }
        Uri uri = several == null ? data.getData() : several.getItemAt(0).getUri();
        if (uri == null) {
            return;
        }
        if (what == SAVE) {
            String job = saving;
            BACKGROUND.execute(() -> save(job, uri));
        } else {
            BACKGROUND.execute(() -> open(what == FOLDER, uri));
        }
    }

    private void open(boolean folder, Uri uri) {
        ContentResolver files = getContentResolver();
        File incoming = new File(getFilesDir(), "incoming");
        try {
            shell().callAttr("remove", incoming.getPath());
            String name = folder ? PackFiles.folderName(files, uri) : PackFiles.fileName(files, uri);
            String title = folder ? name : name.replaceFirst("(?<=.)\\.[^.]+$", "");
            tell("loading", title, "");
            if (folder) {
                PackFiles.copyFolder(files, uri, incoming, (done, total) ->
                        tell("loading", title, done + " of " + total + (total == 1 ? " file" : " files")));
            } else {
                PackFiles.copyFile(files, uri, new File(incoming, name));
            }
            tell("opened", shell().callAttr("adopt", title, incoming.getPath()).toString(), title);
        } catch (Exception problem) {
            tell("failed", "The pack could not be read: " + problem.getMessage());
        }
    }

    private void save(String job, Uri uri) {
        try {
            PackFiles.save(getContentResolver(), new File(shell().callAttr("result", job).toString()), uri);
            String name = PackFiles.fileName(getContentResolver(), uri);
            toast("Saved " + name);
        } catch (Exception problem) {
            tell("say", "The pack could not be saved: " + problem.getMessage());
        }
    }

    private void toast(String text) {
        runOnUiThread(() -> Toast.makeText(this, text, Toast.LENGTH_LONG).show());
    }

    /** Call a function of the page's u3dPage object. */
    private void tell(String function, String... values) {
        JSONArray arguments = new JSONArray();
        for (String value : values) {
            arguments.put(value);
        }
        runOnUiThread(() -> web.evaluateJavascript(
                "u3dPage." + function + ".apply(null, " + arguments + ")", null));
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putString("saving", saving);
    }

    /** Leave the app open: going back must not lose a running conversion. */
    @Override
    public void onBackPressed() {
        moveTaskToBack(true);
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
