package kr.moa.keyboard;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** 상용구: 줄임말(예: ㅇㄴ, @@)을 치면 추천 줄에 펼칠 글을 보여 준다 */
public final class Shortcuts {

    private final LinkedHashMap<String, String> map = new LinkedHashMap<>();

    public static Shortcuts parse(String json) {
        Shortcuts s = new Shortcuts();
        try {
            JSONObject o = new JSONObject(json == null || json.isEmpty() ? "{}" : json);
            Iterator<String> it = o.keys();
            while (it.hasNext()) {
                String k = it.next();
                String v = o.optString(k, "");
                if (!k.trim().isEmpty() && !v.isEmpty()) s.map.put(k.trim(), v);
            }
        } catch (Exception ignored) {
            // 깨진 값은 무시
        }
        return s;
    }

    public String toJson() {
        return new JSONObject(map).toString();
    }

    public Map<String, String> all() {
        return map;
    }

    public void put(String trigger, String text) {
        map.put(trigger.trim(), text);
    }

    public void remove(String trigger) {
        map.remove(trigger);
    }

    public boolean isEmpty() {
        return map.isEmpty();
    }

    /** 줄임말과 똑같이 친 경우의 펼칠 글 (영문은 대소문자 무시) */
    public List<String> match(String token) {
        List<String> out = new ArrayList<>();
        if (token == null || token.isEmpty()) return out;
        String t = token.toLowerCase(Locale.ROOT);
        for (Map.Entry<String, String> e : map.entrySet()) {
            if (e.getKey().toLowerCase(Locale.ROOT).equals(t)) out.add(e.getValue());
        }
        return out;
    }

    /** 커서 바로 앞의 '띄어쓰기 없는 덩어리' (줄임말 후보) */
    public static String tokenBefore(CharSequence before) {
        if (before == null) return "";
        int i = before.length();
        while (i > 0 && !Character.isWhitespace(before.charAt(i - 1))) i--;
        return before.subSequence(i, before.length()).toString();
    }
}
