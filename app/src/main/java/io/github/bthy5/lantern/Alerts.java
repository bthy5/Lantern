package io.github.bthy5.lantern;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.os.Build;
import org.json.JSONArray;
import org.json.JSONObject;

/** Once an hour: tells about new episodes of titles the person follows. */
public class Alerts extends JobService {
    static void plan(Context c) {
        JobScheduler all = c.getSystemService(JobScheduler.class);
        for (JobInfo j : all.getAllPendingJobs()) if (j.getId() == 1) return;
        all.schedule(new JobInfo.Builder(1, new ComponentName(c, Alerts.class)).setPeriodic(3600000).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
    }

    @Override public boolean onStartJob(JobParameters p) {
        Core.POOL.execute(() -> {
            try {
                JSONArray all = new JSONObject(Core.call(this, "alerts", "{}")).optJSONArray("ok");
                for (int i = 0; all != null && i < Math.min(8, all.length()); i++) show(all.getJSONObject(i));
            } catch (Exception e) {
                android.util.Log.w("Lantern", "alerts", e);
            }
            try { update(); } catch (Exception e) { android.util.Log.w("Lantern", "update", e); }
            jobFinished(p, false);
        });
        return true;
    }

    /** Brings Lantern up to date while nobody is using it, where Android allows that without asking. Elsewhere says once that there is a new version. */
    private void update() throws Exception {
        ConnectivityManager net = getSystemService(ConnectivityManager.class);
        if (MainActivity.showing != null || net == null || net.isActiveNetworkMetered()) return;
        boolean quiet = Updater.quiet(this);
        JSONObject got = new JSONObject(Core.call(this, "update", quiet ? "{\"act\":\"auto\"}" : "{}")).optJSONObject("ok");
        if (got == null) return;
        if (quiet) {
            if (MainActivity.showing == null) Updater.install(getApplicationContext(), got.getString("path"));
            return;
        }
        SharedPreferences told = getSharedPreferences("updates", MODE_PRIVATE);
        String version = got.getString("version");
        if (version.equals(told.getString("told", ""))) return;
        told.edit().putString("told", version).apply();
        show(new JSONObject().put("id", 0).put("name", "Lantern " + version + " is ready").put("text", "Open Lantern to update"));
    }

    @Override public boolean onStopJob(JobParameters p) { return false; }

    private void show(JSONObject o) {
        NotificationManager all = getSystemService(NotificationManager.class);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            all.createNotificationChannel(new NotificationChannel("episodes", "New episodes", NotificationManager.IMPORTANCE_DEFAULT));
            b = new Notification.Builder(this, "episodes");
        } else b = new Notification.Builder(this);
        int id = o.optInt("id");
        Intent open = new Intent(this, MainActivity.class).putExtra("title", id).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_NEW_TASK);
        all.notify(id, b.setSmallIcon(R.drawable.ic_note).setContentTitle(o.optString("name")).setContentText(o.optString("text")).setAutoCancel(true).setColor(0xFFFFB454)
                .setContentIntent(PendingIntent.getActivity(this, id, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)).build());
    }
}
