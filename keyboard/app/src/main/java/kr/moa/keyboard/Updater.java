package kr.moa.keyboard;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.Build;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * 새 버전 확인과 설치.
 * GitHub 저장소의 릴리스(태그 keyboard-v1.7 등)에 올라온 moa-keyboard.apk 를 받아 설치한다.
 * 직접 설치한 앱이라 안드로이드가 설치 확인 화면을 한 번 띄운다(학습 데이터·설정은 그대로).
 */
public final class Updater {

    static final String RELEASES = "https://api.github.com/repos/kimjs3176-prog/marketing/releases?per_page=30";
    static final String TAG_PREFIX = "keyboard-v";
    static final long CHECK_EVERY_MS = 24L * 60 * 60 * 1000;

    /** 찾은 새 버전 */
    public static final class Release {
        public final String version;
        public final String apkUrl;
        public final String notes;

        Release(String version, String apkUrl, String notes) {
            this.version = version;
            this.apkUrl = apkUrl;
            this.notes = notes;
        }
    }

    public interface Progress {
        void onProgress(int percent);

        void onError(String message);
    }

    private Updater() {
    }

    /** "1.10" > "1.9" 처럼 숫자로 비교 */
    static int compareVersions(String a, String b) {
        String[] x = a.split("\\."), y = b.split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            int p = i < x.length ? num(x[i]) : 0, q = i < y.length ? num(y[i]) : 0;
            if (p != q) return Integer.compare(p, q);
        }
        return 0;
    }

    private static int num(String s) {
        int n = 0;
        for (char c : s.toCharArray()) {
            if (c < '0' || c > '9') break;
            n = n * 10 + (c - '0');
        }
        return n;
    }

    /** 릴리스 목록(JSON)에서 지금 버전보다 새로운 가장 높은 버전. 없으면 null */
    static Release pickNewest(String json, String current) throws Exception {
        JSONArray a = new JSONArray(json);
        Release best = null;
        for (int i = 0; i < a.length(); i++) {
            JSONObject r = a.getJSONObject(i);
            if (r.optBoolean("draft") || r.optBoolean("prerelease")) continue;
            String tag = r.optString("tag_name", "");
            if (!tag.startsWith(TAG_PREFIX)) continue;
            String ver = tag.substring(TAG_PREFIX.length());
            String apk = null;
            JSONArray assets = r.optJSONArray("assets");
            for (int j = 0; assets != null && j < assets.length(); j++) {
                JSONObject as = assets.getJSONObject(j);
                if (as.optString("name").endsWith(".apk")) apk = as.optString("browser_download_url");
            }
            if (apk == null || apk.isEmpty()) continue;
            if (compareVersions(ver, current) <= 0) continue;
            if (best == null || compareVersions(ver, best.version) > 0) {
                best = new Release(ver, apk, r.optString("body", ""));
            }
        }
        return best;
    }

    static String currentVersion(Context c) {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName;
        } catch (Exception e) {
            return "0";
        }
    }

    private static HttpURLConnection open(String url) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setConnectTimeout(15000);
        h.setReadTimeout(30000);
        h.setInstanceFollowRedirects(true);
        h.setRequestProperty("User-Agent", "MoaKeyboard-Updater");
        return h;
    }

    /** 새 버전 확인 (작업 스레드에서 부를 것). 없으면 null */
    public static Release check(Context c) throws Exception {
        HttpURLConnection h = open(RELEASES);
        h.setRequestProperty("Accept", "application/vnd.github+json");
        try (InputStream in = h.getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return pickNewest(out.toString("UTF-8"), currentVersion(c));
        } finally {
            h.disconnect();
        }
    }

    /** 확인 결과를 저장해 두고(키보드 막대에 알림), 찾은 버전을 돌려준다 */
    public static Release checkAndRemember(Context c) throws Exception {
        Release r = check(c);
        Prefs.get(c).edit()
                .putLong(Prefs.UPDATE_CHECKED, System.currentTimeMillis())
                .putString(Prefs.UPDATE_VERSION, r == null ? "" : r.version)
                .putString(Prefs.UPDATE_URL, r == null ? "" : r.apkUrl)
                .apply();
        return r;
    }

    /** 저장해 둔 새 버전 (지금 버전보다 높을 때만) */
    public static Release remembered(Context c) {
        String v = Prefs.get(c).getString(Prefs.UPDATE_VERSION, "");
        String u = Prefs.get(c).getString(Prefs.UPDATE_URL, "");
        if (v.isEmpty() || u.isEmpty() || compareVersions(v, currentVersion(c)) <= 0) return null;
        return new Release(v, u, "");
    }

    /** APK 를 받아 설치를 시작한다 (작업 스레드에서 부를 것) */
    public static void install(Context c, Release r, Progress p) {
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        int sessionId = -1;
        try {
            PackageInstaller.SessionParams params =
                    new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            params.setAppPackageName(c.getPackageName());
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                // 한 번 이 앱으로 업데이트한 뒤에는 확인 화면 없이 설치될 수도 있다
                params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
            }
            sessionId = pi.createSession(params);
            try (PackageInstaller.Session s = pi.openSession(sessionId)) {
                HttpURLConnection h = open(r.apkUrl);
                long total = h.getContentLengthLong();
                try (InputStream in = h.getInputStream();
                     OutputStream out = s.openWrite("moa-keyboard.apk", 0, total > 0 ? total : -1)) {
                    byte[] buf = new byte[65536];
                    long done = 0;
                    int n, last = -1;
                    while ((n = in.read(buf)) > 0) {
                        out.write(buf, 0, n);
                        done += n;
                        int pct = total > 0 ? (int) (done * 100 / total) : -1;
                        if (pct != last) {
                            last = pct;
                            p.onProgress(pct);
                        }
                    }
                    s.fsync(out);
                } finally {
                    h.disconnect();
                }
                Intent done = new Intent(c, Receiver.class);
                int flags = PendingIntent.FLAG_UPDATE_CURRENT
                        | (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ? PendingIntent.FLAG_MUTABLE : 0);
                PendingIntent pend = PendingIntent.getBroadcast(c, sessionId, done, flags);
                s.commit(pend.getIntentSender());
            }
        } catch (Exception e) {
            if (sessionId >= 0) {
                try {
                    pi.abandonSession(sessionId);
                } catch (Exception ignored) {
                    // 이미 닫힘
                }
            }
            p.onError(e.getMessage() == null ? e.toString() : e.getMessage());
        }
    }

    /** 설치 진행 결과를 받는다: 확인이 필요하면 확인 화면을 띄운다 */
    public static final class Receiver extends BroadcastReceiver {
        @Override
        public void onReceive(Context c, Intent i) {
            int status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent confirm = i.getParcelableExtra(Intent.EXTRA_INTENT);
                if (confirm != null) {
                    confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    c.startActivity(confirm);
                }
            } else if (status != PackageInstaller.STATUS_SUCCESS) {
                String msg = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
                Toast.makeText(c, "업데이트를 설치하지 못했습니다" + (msg == null ? "" : ": " + msg),
                        Toast.LENGTH_LONG).show();
            }
        }
    }
}
