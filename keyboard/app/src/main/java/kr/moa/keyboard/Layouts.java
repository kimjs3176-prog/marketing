package kr.moa.keyboard;

import java.util.ArrayList;
import java.util.List;

/**
 * 태블릿용 자판 배열. 모든 줄의 폭 합은 {@link #UNITS} 단위다.
 */
public final class Layouts {
    public static final float UNITS = 11.5f;

    public static final int FIELD_NORMAL = 0;
    public static final int FIELD_EMAIL = 1;
    public static final int FIELD_URL = 2;

    private static final String KO_R1 = "ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔ";
    private static final String KO_R1_SHIFT = "ㅃㅉㄸㄲㅆㅛㅕㅑㅒㅖ";
    private static final String KO_R2 = "ㅁㄴㅇㄹㅎㅗㅓㅏㅣ";
    private static final String KO_R3 = "ㅋㅌㅊㅍㅠㅜㅡ";
    private static final String EN_R1 = "qwertyuiop";
    private static final String EN_R2 = "asdfghjkl";
    private static final String EN_R3 = "zxcvbnm";

    private static final String[] HINT_R1_NUM = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "0"};
    private static final String[] HINT_R1_SYM = {"+", "×", "÷", "=", "/", "_", "<", ">", "[", "]"};
    private static final String[] HINT_R2 = {"!", "@", "#", "$", "%", "^", "&", "*", "("};
    private static final String[] HINT_R3 = {"-", "'", "\"", ":", ";", "/", "?"};

    private static final String[][] SYM1 = {
            {"+", "×", "÷", "=", "/", "_", "<", ">", "[", "]"},
            {"!", "@", "#", "$", "%", "^", "&", "*", "(", ")"},
            {"-", "'", "\"", ":", ";", ",", ".", "?", "~"},
    };
    private static final String[][] SYM2 = {
            {"`", "|", "\\", "{", "}", "€", "£", "¥", "₩", "°"},
            {"•", "○", "●", "□", "■", "♤", "♡", "◇", "♧", "☆"},
            {"℃", "★", "※", "《", "》", "「", "」", "·", "…"},
    };

    private Layouts() {
    }

    public static List<List<Key>> build(boolean korean, boolean shifted, boolean symbols, int symPage,
                                        boolean numberRow, int field) {
        List<List<Key>> rows = new ArrayList<>();
        if (symbols) {
            rows.add(numberRow());
            String[][] s = symPage == 0 ? SYM1 : SYM2;
            List<Key> r1 = new ArrayList<>();
            for (String c : s[0]) r1.add(Key.ch(c, null));
            r1.add(Key.fn(Key.DELETE, null, 1.5f));
            rows.add(r1);

            List<Key> r2 = new ArrayList<>();
            for (String c : s[1]) r2.add(Key.ch(c, null));
            r2.add(Key.fn(Key.ENTER, null, 1.5f));
            rows.add(r2);

            String page = symPage == 0 ? "1/2" : "2/2";
            List<Key> r3 = new ArrayList<>();
            r3.add(Key.fn(Key.PAGE, page, 1.25f));
            for (String c : s[2]) r3.add(Key.ch(c, null));
            r3.add(Key.fn(Key.PAGE, page, 1.25f));
            rows.add(r3);

            rows.add(bottomRow(korean ? "가" : "ABC", korean, field));
            return rows;
        }

        if (numberRow) rows.add(numberRow());

        String r1s = korean ? (shifted ? KO_R1_SHIFT : KO_R1) : caseOf(EN_R1, shifted);
        String r2s = korean ? KO_R2 : caseOf(EN_R2, shifted);
        String r3s = korean ? KO_R3 : caseOf(EN_R3, shifted);
        String[] r1hints = numberRow ? HINT_R1_SYM : HINT_R1_NUM;

        List<Key> r1 = new ArrayList<>();
        for (int i = 0; i < r1s.length(); i++) r1.add(Key.ch(String.valueOf(r1s.charAt(i)), r1hints[i]));
        r1.add(Key.fn(Key.DELETE, null, 1.5f));
        rows.add(r1);

        List<Key> r2 = new ArrayList<>();
        r2.add(new Key(Key.GAP, null, null, null, 0.5f, false));
        for (int i = 0; i < r2s.length(); i++) r2.add(Key.ch(String.valueOf(r2s.charAt(i)), HINT_R2[i]));
        r2.add(Key.fn(Key.ENTER, null, 2f));
        rows.add(r2);

        List<Key> r3 = new ArrayList<>();
        r3.add(Key.fn(Key.SHIFT, null, 1.25f));
        for (int i = 0; i < r3s.length(); i++) r3.add(Key.ch(String.valueOf(r3s.charAt(i)), HINT_R3[i]));
        r3.add(Key.ch(",", "~"));
        r3.add(Key.ch(".", "…"));
        r3.add(Key.fn(Key.SHIFT, null, 1.25f));
        rows.add(r3);

        rows.add(bottomRow("!#1", korean, field));
        return rows;
    }

    private static List<Key> numberRow() {
        List<Key> r = new ArrayList<>();
        for (int i = 1; i <= 10; i++) {
            String n = String.valueOf(i % 10);
            r.add(new Key(Key.TEXT, n, n, null, UNITS / 10f, false));
        }
        return r;
    }

    private static List<Key> bottomRow(String symLabel, boolean korean, int field) {
        List<Key> r = new ArrayList<>();
        r.add(Key.fn(Key.SYMBOL, symLabel, 1.5f));
        r.add(Key.fn(Key.LANG, "한/영", 1.25f));
        r.add(Key.fn(Key.EMOJI, null, 1f));
        r.add(new Key(Key.SPACE, null, " ", null, 5f, false));
        if (field == FIELD_EMAIL) {
            r.add(new Key(Key.TEXT, "@", "@", ".com", 1f, false));
        } else if (field == FIELD_URL) {
            r.add(new Key(Key.TEXT, "/", "/", ".com", 1f, false));
        } else {
            r.add(new Key(Key.TEXT, "?", "?", "!", 1f, false));
        }
        r.add(Key.fn(Key.LEFT, null, 0.875f));
        r.add(Key.fn(Key.RIGHT, null, 0.875f));
        return r;
    }

    private static String caseOf(String s, boolean upper) {
        return upper ? s.toUpperCase(java.util.Locale.ROOT) : s;
    }
}
