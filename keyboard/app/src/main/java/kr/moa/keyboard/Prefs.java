package kr.moa.keyboard;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;

/** 설정 값 이름과 기본값 */
public final class Prefs {
    public static final String FILE = "moa_keyboard";

    public static final String THEME = "theme";             // system | light | dark
    public static final String HEIGHT = "height";           // small | normal | large
    public static final String KO_LAYOUT = "ko_layout";     // qwerty | danmoeum | cheonjiin
    public static final String NUMBER_ROW = "number_row";
    public static final String LONG_DOUBLE = "long_double";       // 길게 눌러 쌍자음
    public static final String DOUBLE_TAP = "double_tap_cons";    // 같은 자음 두 번 → 쌍자음
    public static final String LONG_PRESS = "long_press_ms";    // 길게 누르기 시간(ms)
    public static final String SPLIT = "split";                 // 분리형 자판
    public static final String TOUCH_LEARN = "touch_learn";     // 손버릇 보정
    public static final String TOUCH_BX = "touch_bx";
    public static final String TOUCH_BY = "touch_by";
    public static final String EXTRA_BOTTOM = "extra_bottom";   // 아래 여백 더하기(dp)
    public static final String KO_ON_EN = "ko_on_en";       // 영문 자판에 한글 작게 표시
    public static final String VIBRATE = "vibrate";
    public static final String SOUND = "sound";
    public static final String AUTO_CAP = "auto_cap";
    public static final String DOUBLE_SPACE = "double_space";
    public static final String KOREAN = "korean";           // 마지막 언어
    public static final String RECENT_EMOJI = "recent_emoji";
    public static final String CLIPS = "clips";
    public static final String SUGGEST = "suggest";               // 단어 추천 표시
    public static final String AUTOCORRECT = "autocorrect";       // 오타 자동 수정
    public static final String USER_WORDS = "user_words";         // 익힌 단어 {단어: 횟수}
    public static final String USER_WORDS_RESET = "user_words_reset";

    private Prefs() {
    }

    public static SharedPreferences get(Context c) {
        return c.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public static KbTheme theme(Context c) {
        String t = get(c).getString(THEME, "system");
        if ("light".equals(t)) return KbTheme.LIGHT;
        if ("dark".equals(t)) return KbTheme.DARK;
        int night = c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return night == Configuration.UI_MODE_NIGHT_YES ? KbTheme.DARK : KbTheme.LIGHT;
    }

    /** 한 줄 높이(dp) */
    public static float rowHeightDp(Context c) {
        Configuration cfg = c.getResources().getConfiguration();
        boolean tablet = cfg.smallestScreenWidthDp >= 600;
        boolean land = cfg.orientation == Configuration.ORIENTATION_LANDSCAPE;
        float base = tablet ? (land ? 52 : 60) : (land ? 42 : 52);
        String h = get(c).getString(HEIGHT, "normal");
        if ("small".equals(h)) return base * 0.86f;
        if ("large".equals(h)) return base * 1.14f;
        return base;
    }
}
