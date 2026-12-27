package io.github.bthy5.lantern;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;

/** Installs a new version of Lantern. Android only takes one that is signed with the same key as this one. */
public class Updater extends BroadcastReceiver {
    private static String waiting;

    /** Whether Android will let Lantern update itself without asking: from Android 12, once Lantern installed itself before. */
    static boolean quiet(Context c) {
        if (Build.VERSION.SDK_INT < 31 || !c.getPackageManager().canRequestPackageInstalls()) return false;
        try {
            return c.getPackageName().equals(c.getPackageManager().getInstallSourceInfo(c.getPackageName()).getInstallingPackageName());
        } catch (Exception e) {
            return false;
        }
    }

    /** First makes sure that Lantern may install, which the person allows once. */
    static void start(Activity a, String path) {
        if (Build.VERSION.SDK_INT >= 26 && !a.getPackageManager().canRequestPackageInstalls()) {
            waiting = path;
            try {
                a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName())));
                return;
            } catch (ActivityNotFoundException e) {
                try {
                    a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES));
                    return;
                } catch (ActivityNotFoundException none) {
                    waiting = null;         // the installer asks by itself then
                }
            }
        }
        Core.POOL.execute(() -> install(a.getApplicationContext(), path));
    }

    /** Back from allowing it. */
    static void carryOn(Activity a) {
        String path = waiting;
        waiting = null;
        if (path == null) return;
        if (Build.VERSION.SDK_INT >= 26 && !a.getPackageManager().canRequestPackageInstalls()) tell("Lantern needs to be allowed to install it.");
        else Core.POOL.execute(() -> install(a.getApplicationContext(), path));
    }

    private static void tell(String why) {
        MainActivity a = MainActivity.showing;
        if (a != null) a.failed(why);
    }

    static void install(Context c, String path) {
        File f = new File(path);
        PackageInstaller all = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName());
        if (Build.VERSION.SDK_INT >= 31) p.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        try {
            int id = all.createSession(p);
            try (PackageInstaller.Session s = all.openSession(id)) {
                try (InputStream in = new FileInputStream(f); OutputStream out = s.openWrite("lantern.apk", 0, f.length())) {
                    byte[] b = new byte[1 << 16];
                    for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
                    s.fsync(out);
                }
                int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                s.commit(PendingIntent.getBroadcast(c, id, new Intent(c, Updater.class), flags).getIntentSender());
            }
        } catch (Exception e) {
            Log.e("Lantern", "update", e);
            tell("Try again in a moment.");
        }
    }

    @Override public void onReceive(Context c, Intent i) {
        int status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent ask = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (ask != null) c.startActivity(ask.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } else if (status != PackageInstaller.STATUS_SUCCESS) {
            Log.w("Lantern", "update: " + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
            if (status != PackageInstaller.STATUS_FAILURE_ABORTED) tell(status == PackageInstaller.STATUS_FAILURE_STORAGE ? "There is not enough free space." : "Android said: " + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
        }
    }
}
