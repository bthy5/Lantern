package io.github.bthy5.lantern;

import android.content.ComponentName;
import android.content.Context;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.widget.Toast;
import java.util.List;
import org.json.JSONObject;

/** With the person's leave, looks at the name and position of what other apps are playing, so that Lantern can note
 *  the episode. Android ties this to notification access. Lantern does not read any notification. */
public class Watcher extends NotificationListenerService {
    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile boolean on;

    static boolean allowed(Context c) {
        String all = Settings.Secure.getString(c.getContentResolver(), "enabled_notification_listeners");
        return all != null && all.contains(c.getPackageName() + "/");
    }

    @Override public void onListenerConnected() {
        on = true;
        main.removeCallbacksAndMessages(null);
        main.post(this::look);
    }

    @Override public void onListenerDisconnected() {
        on = false;
        main.removeCallbacksAndMessages(null);
    }

    private void look() {
        if (!on) return;
        boolean busy = false;
        try {
            MediaSessionManager all = getSystemService(MediaSessionManager.class);
            List<MediaController> now = all.getActiveSessions(new ComponentName(this, Watcher.class));
            for (MediaController c : now) busy |= tell(c);
        } catch (SecurityException e) {
            on = false;     // access was taken back
            return;
        } catch (RuntimeException e) {
            busy = false;
        }
        main.postDelayed(this::look, busy ? 5000 : 20000);
    }

    private static String text(MediaMetadata m, String... keys) {
        for (String k : keys) {
            CharSequence t = m.getText(k);
            if (t != null && t.toString().trim().length() > 0) return t.toString().trim();
        }
        return "";
    }

    private boolean tell(MediaController c) {
        PlaybackState s = c.getPlaybackState();
        MediaMetadata m = c.getMetadata();
        if (s == null || s.getState() != PlaybackState.STATE_PLAYING || m == null || c.getPackageName().equals(getPackageName())) return false;
        long length = m.getLong(MediaMetadata.METADATA_KEY_DURATION), at = s.getPosition() + (long) ((SystemClock.elapsedRealtime() - s.getLastPositionUpdateTime()) * s.getPlaybackSpeed());
        String title = text(m, MediaMetadata.METADATA_KEY_TITLE, MediaMetadata.METADATA_KEY_DISPLAY_TITLE);
        if (length > 0 && length < 180000 || title.isEmpty()) return true;
        try {
            JSONObject o = new JSONObject().put("app", c.getPackageName()).put("title", title)
                    .put("artist", text(m, MediaMetadata.METADATA_KEY_ARTIST, MediaMetadata.METADATA_KEY_DISPLAY_SUBTITLE, MediaMetadata.METADATA_KEY_ALBUM_ARTIST))
                    .put("album", text(m, MediaMetadata.METADATA_KEY_ALBUM, MediaMetadata.METADATA_KEY_DISPLAY_DESCRIPTION)).put("length", Math.max(0, length / 1000)).put("position", Math.max(0, at / 1000));
            Core.POOL.execute(() -> {
                JSONObject got = null;
                try {
                    got = new JSONObject(Core.call(this, "playing", o.toString())).optJSONObject("ok");
                } catch (Exception e) {
                    return;
                }
                if (got == null) return;
                String name = got.optString("name");
                int episode = got.optInt("episode");
                MainActivity a = MainActivity.showing;
                if (a != null) a.noted(name, episode);
                else main.post(() -> Toast.makeText(this, "Lantern noted episode " + episode + " of " + name, Toast.LENGTH_LONG).show());
            });
        } catch (org.json.JSONException e) {
            return true;
        }
        return true;
    }
}
