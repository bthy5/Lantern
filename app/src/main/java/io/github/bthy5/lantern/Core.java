package io.github.bthy5.lantern;

import android.content.Context;
import android.util.Log;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

/** Lantern's own code, which is Python and shared with the Kodi add-on. */
final class Core {
    static final ExecutorService POOL = Executors.newFixedThreadPool(5);
    private static PyObject module;

    private Core() { }

    private static synchronized PyObject get(Context c) {
        if (module == null) {
            Context app = c.getApplicationContext();
            if (!Python.isStarted()) Python.start(new AndroidPlatform(app));
            PyObject m = Python.getInstance().getModule("lantern_app");
            m.callAttr("start", new File(app.getFilesDir(), "lantern").getPath(), BuildConfig.VERSION_NAME);
            module = m;
        }
        return module;
    }

    /** Not for the main thread. Always returns JSON, with either "ok" or "error" in it. */
    static String call(Context c, String method, String args) {
        try {
            return get(c).callAttr("call", method, args).toString();
        } catch (Throwable e) {
            Log.e("Lantern", method, e);
            return "{\"error\":" + JSONObject.quote("Something went wrong. Please try again.") + "}";
        }
    }
}
