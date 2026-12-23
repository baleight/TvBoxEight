package it.tvboxeight;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Una versione pubblicata su GitHub, letta dalla risposta di /releases/latest. */
final class Release {
    static final String REPO = "baleight/TvBoxEight";
    static final String APK = "TvBoxEight.apk";
    private static final String DOWNLOADS = "https://github.com/" + REPO + "/releases/download/";
    final String version, url, sha256;

    private Release(String version, String url, String sha256) {
        this.version = version;
        this.url = url;
        this.sha256 = sha256;
    }

    /** Ritorna la versione se è più nuova di quella installata e ha un'app verificabile, altrimenti null. */
    static Release newer(String json, String installed) throws JSONException {
        JSONObject r = new JSONObject(json);
        String version = r.optString("tag_name").replaceFirst("^v", "");
        if (r.optBoolean("draft") || r.optBoolean("prerelease") || code(version) <= code(installed)) return null;
        JSONArray assets = r.optJSONArray("assets");
        for (int i = 0; assets != null && i < assets.length(); i++) {
            JSONObject a = assets.getJSONObject(i);
            String url = a.optString("browser_download_url"), digest = a.optString("digest");
            if (APK.equals(a.optString("name")) && url.startsWith(DOWNLOADS) && digest.matches("sha256:[0-9a-f]{64}")) {
                return new Release(version, url, digest.substring(7));
            }
        }
        return null;
    }

    /** 1.2.3 -> 10203, come il versionCode calcolato da build.py; -1 se non è una versione. */
    static int code(String version) {
        if (version == null || !version.matches("\\d{1,3}\\.\\d{1,2}\\.\\d{1,2}")) return -1;
        String[] p = version.split("\\.");
        return Integer.parseInt(p[0]) * 10000 + Integer.parseInt(p[1]) * 100 + Integer.parseInt(p[2]);
    }
}
