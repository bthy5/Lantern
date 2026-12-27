package io.github.bthy5.lantern;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/** Finds the installed app of a streaming service by its name, such as Prime Video for "Amazon Prime Video". */
final class Apps {
    static final String KODI = "org.xbmc.kodi";

    private Apps() { }

    private static String plain(String s) {
        return s.toLowerCase(Locale.ROOT).replace("+", "plus").replaceAll("\\b(amazon|tv|app|for android)\\b", "").replaceAll("[^\\p{L}\\p{N}]", "");
    }

    static String find(Context c, String site) {
        String want = plain(site == null ? "" : site);
        if (want.length() < 3) return null;
        PackageManager pm = c.getPackageManager();
        Map<String, String> found = new LinkedHashMap<>();
        for (String kind : new String[] {Intent.CATEGORY_LEANBACK_LAUNCHER, Intent.CATEGORY_LAUNCHER})
            for (ResolveInfo r : pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(kind), 0))
                found.put(r.activityInfo.packageName, plain(String.valueOf(r.loadLabel(pm))));
        found.remove(c.getPackageName());
        for (Map.Entry<String, String> e : found.entrySet()) if (e.getValue().equals(want)) return e.getKey();
        for (Map.Entry<String, String> e : found.entrySet()) {
            String have = e.getValue();
            if (have.length() >= 4 && (have.startsWith(want) || want.startsWith(have))) return e.getKey();
        }
        return null;
    }

    static Intent launcher(Context c, String pkg) {
        PackageManager pm = c.getPackageManager();
        Intent i = pm.getLeanbackLaunchIntentForPackage(pkg);
        return i != null ? i : pm.getLaunchIntentForPackage(pkg);
    }
}
