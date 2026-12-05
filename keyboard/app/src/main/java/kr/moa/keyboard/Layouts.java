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

    /** 한글 자판 종류 */
    public static final String KO_QWERTY = "qwerty";       // 두벌식
    public static final String KO_DANMOEUM = "danmoeum";   // 단모음
    public static final String KO_CHEONJIIN = "cheonjiin"; // 천지인

    private static final String DM_R1 = "ㅂㅈㄷㄱㅅㅗㅐㅔ";
    private static final String DM_R1_SHIFT = "ㅃㅉㄸㄲㅆㅗㅒㅖ";
    private static final String DM_R2 = "ㅁㄴㅇㄹㅎㅓㅏㅣ";
    private static final String DM_R3 = "ㅋㅌㅊㅍㅜㅡ";
    private static final String[] DM_HINT_R1_NUM = {"1", "2", "3", "4", "5", "6", "7", "8"};
    private static final String[] DM_HINT_R1_SYM = {"+", "×", "÷", "=", "/", "_", "<", ">"};
    private static final String[] DM_HINT_R2 = {"!", "@", "#", "$", "%", "^", "&", "*"};
    private static final String[] DM_HINT_R3 = {"-", "'", "\"", ":", ";", "?"};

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

    public static List<List<Key>> build(boolean korean, String koLayout, boolean shifted, boolean symbols,
                                        int symPage, boolean numberRow, int field) {
        return build(korean, koLayout, shifted, symbols, symPage, numberRow, field, true);
    }

    /** @param koOnEnglish 영문 자판 키에 같은 자리 두벌식 자모를 작게 표시 */
    public static List<List<Key>> build(boolean korean, String koLayout, boolean shifted, boolean symbols,
                                        int symPage, boolean numberRow, int field, boolean koOnEnglish) {
        return build(korean, koLayout, shifted, symbols, symPage, numberRow, field, koOnEnglish, true);
    }

    /** 홑자음 → 길게 누르면 들어갈 쌍자음(쌍모음) */
    private static final String DOUBLE_FROM = "ㅂㅈㄷㄱㅅㅐㅔ";
    private static final String DOUBLE_TO = "ㅃㅉㄸㄲㅆㅒㅖ";

    /** @param longDouble 한글 자판에서 ㄱ 을 길게 누르면 ㄲ (힌트도 ㄲ 로 표시) */
    public static List<List<Key>> build(boolean korean, String koLayout, boolean shifted, boolean symbols,
                                        int symPage, boolean numberRow, int field, boolean koOnEnglish,
                                        boolean longDouble) {
        List<List<Key>> rows = buildRows(korean, koLayout, shifted, symbols, symPage, numberRow, field, koOnEnglish);
        if (korean && !symbols && longDouble && !KO_CHEONJIIN.equals(koLayout)) {
            for (List<Key> row : rows) {
                for (int i = 0; i < row.size(); i++) {
                    Key k = row.get(i);
                    if (k.code != Key.TEXT || k.label == null || k.label.length() != 1) continue;
                    int d = DOUBLE_FROM.indexOf(k.label.charAt(0));
                    if (d >= 0) row.set(i, new Key(Key.TEXT, k.label, k.text,
                            String.valueOf(DOUBLE_TO.charAt(d)), k.width, false));
                }
            }
        }
        return rows;
    }

    private static List<List<Key>> buildRows(boolean korean, String koLayout, boolean shifted, boolean symbols,
                                             int symPage, boolean numberRow, int field, boolean koOnEnglish) {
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
        if (korean && KO_CHEONJIIN.equals(koLayout)) {
            cheonjiin(rows);
            return rows;
        }
        if (korean && KO_DANMOEUM.equals(koLayout)) {
            danmoeum(rows, shifted, numberRow);
            rows.add(bottomRow("!#1", korean, field));
            return rows;
        }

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

        if (!korean && koOnEnglish) {
            int base = numberRow ? 1 : 0;
            addSub(rows.get(base), KO_R1);
            addSub(rows.get(base + 1), KO_R2);
            addSub(rows.get(base + 2), KO_R3);
        }

        rows.add(bottomRow("!#1", korean, field));
        return rows;
    }

    /** 줄의 글자 키에 차례로 한글 자모를 붙인다(기능 키·여백·, . 는 건너뜀) */
    private static void addSub(List<Key> row, String jamo) {
        int i = 0;
        for (Key k : row) {
            if (k.code != Key.TEXT || i >= jamo.length()) continue;
            if (!Character.isLetter(k.label.charAt(0))) continue;
            k.sub = String.valueOf(jamo.charAt(i++));
        }
    }

    /** 단모음: 모음 6개만, 같은 키 두 번으로 ㅑㅕㅛㅠ·쌍자음 */
    private static void danmoeum(List<List<Key>> rows, boolean shifted, boolean numberRow) {
        String r1s = shifted ? DM_R1_SHIFT : DM_R1;
        String[] r1hints = numberRow ? DM_HINT_R1_SYM : DM_HINT_R1_NUM;
        List<Key> r1 = new ArrayList<>();
        for (int i = 0; i < r1s.length(); i++) r1.add(wide(String.valueOf(r1s.charAt(i)), r1hints[i]));
        r1.add(Key.fn(Key.DELETE, null, 1.5f));
        rows.add(r1);

        List<Key> r2 = new ArrayList<>();
        for (int i = 0; i < DM_R2.length(); i++) r2.add(wide(String.valueOf(DM_R2.charAt(i)), DM_HINT_R2[i]));
        r2.add(Key.fn(Key.ENTER, null, 1.5f));
        rows.add(r2);

        List<Key> r3 = new ArrayList<>();
        r3.add(Key.fn(Key.SHIFT, null, 1.5f));
        for (int i = 0; i < DM_R3.length(); i++) r3.add(wide(String.valueOf(DM_R3.charAt(i)), DM_HINT_R3[i]));
        r3.add(wide(",", "~"));
        r3.add(wide(".", "…"));
        rows.add(r3);
    }

    private static Key wide(String s, String hint) {
        return new Key(Key.TEXT, s, s, hint, 1.25f, false);
    }

    /** 천지인: ㅣㆍㅡ / ㄱㅋ ㄴㄹ ㄷㅌ / ㅂㅍ ㅅㅎ ㅈㅊ / .,?! ㅇㅁ */
    private static void cheonjiin(List<List<Key>> rows) {
        List<Key> r1 = new ArrayList<>();
        r1.add(Key.fn(Key.LANG, "한/영", 1.5f));
        r1.add(cji("ㅣ", "ㅣ"));
        r1.add(cji("ㆍ", "ㆍ"));
        r1.add(cji("ㅡ", "ㅡ"));
        r1.add(Key.fn(Key.DELETE, null, 2.5f));
        rows.add(r1);

        List<Key> r2 = new ArrayList<>();
        r2.add(Key.fn(Key.EMOJI, null, 1.5f));
        r2.add(cji("ㄱ", "ㄱㅋ"));
        r2.add(cji("ㄴ", "ㄴㄹ"));
        r2.add(cji("ㄷ", "ㄷㅌ"));
        r2.add(Key.fn(Key.ENTER, null, 2.5f));
        rows.add(r2);

        List<Key> r3 = new ArrayList<>();
        r3.add(new Key(Key.TEXT, "?", "?", "!", 1.5f, true));
        r3.add(cji("ㅂ", "ㅂㅍ"));
        r3.add(cji("ㅅ", "ㅅㅎ"));
        r3.add(cji("ㅈ", "ㅈㅊ"));
        r3.add(Key.fn(Key.LEFT, null, 1.25f));
        r3.add(Key.fn(Key.RIGHT, null, 1.25f));
        rows.add(r3);

        List<Key> r4 = new ArrayList<>();
        r4.add(Key.fn(Key.SYMBOL, "!#1", 1.5f));
        r4.add(new Key(Key.PUNCT, ".,?!", null, null, 2.5f, false));
        r4.add(cji("ㅇ", "ㅇㅁ"));
        r4.add(new Key(Key.SPACE, null, " ", null, 5f, false));
        rows.add(r4);
    }

    private static Key cji(String key, String label) {
        return new Key(Key.CJI, label, key, null, 2.5f, false);
    }

    /** 분리형(엄지 타자용): 각 줄 가운데에 빈칸을 넣어 자판을 좌우로 가른다 */
    public static List<List<Key>> split(List<List<Key>> rows) {
        final float gap = 2f;
        List<List<Key>> out = new ArrayList<>();
        for (List<Key> row : rows) {
            List<Key> r = new ArrayList<>(row);
            int spaceAt = -1;
            for (int i = 0; i < r.size(); i++) if (r.get(i).code == Key.SPACE) spaceAt = i;
            if (spaceAt >= 0) {
                // 스페이스를 반으로 나눠 양쪽 엄지가 모두 닿게
                Key sp = r.get(spaceAt);
                float half = sp.width / 2f;
                r.set(spaceAt, new Key(Key.SPACE, null, " ", null, half, false));
                r.add(spaceAt + 1, new Key(Key.GAP, null, null, null, gap, false));
                r.add(spaceAt + 2, new Key(Key.SPACE, null, " ", null, half, false));
            } else {
                float total = 0;
                for (Key k : r) total += k.width;
                float target = total / 2f - 0.25f, cum = 0, bestD = Float.MAX_VALUE;
                int at = r.size() / 2;
                for (int i = 0; i < r.size() - 1; i++) {
                    cum += r.get(i).width;
                    float d = Math.abs(cum - target);
                    if (d < bestD - 0.001f) {
                        bestD = d;
                        at = i + 1;
                    }
                }
                r.add(at, new Key(Key.GAP, null, null, null, gap, false));
            }
            out.add(r);
        }
        return out;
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

    /** 숫자 패드의 종류 */
    public static final int PAD_NUMBER = 0;
    public static final int PAD_PHONE = 1;
    public static final int PAD_DATETIME = 2;

    /** 숫자 칸(전화번호·숫자·날짜)용 큰 숫자 패드 */
    public static List<List<Key>> numpad(int kind) {
        String[] side = kind == PAD_PHONE ? new String[]{"+", "-", "("}
                : kind == PAD_DATETIME ? new String[]{"-", "/", ":"}
                : new String[]{"+", "-", ","};
        List<List<Key>> rows = new ArrayList<>();
        String[] digits = {"123", "456", "789"};
        int[] right = {Key.DELETE, Key.ENTER, Key.SPACE};
        for (int r = 0; r < 3; r++) {
            List<Key> row = new ArrayList<>();
            row.add(new Key(Key.TEXT, side[r], side[r], null, 2f, true));
            for (char d : digits[r].toCharArray()) {
                String n = String.valueOf(d);
                row.add(new Key(Key.TEXT, n, n, null, 2.5f, false));
            }
            if (right[r] == Key.SPACE) row.add(new Key(Key.SPACE, null, " ", null, 2f, true));
            else row.add(Key.fn(right[r], null, 2f));
            rows.add(row);
        }
        List<Key> r4 = new ArrayList<>();
        r4.add(Key.fn(Key.SYMBOL, "!#1", 2f));
        String a = kind == PAD_PHONE ? "*" : ".";
        String b = kind == PAD_PHONE ? "#" : kind == PAD_DATETIME ? "," : "=";
        r4.add(new Key(Key.TEXT, a, a, null, 2.5f, false));
        r4.add(new Key(Key.TEXT, "0", "0", null, 2.5f, false));
        r4.add(new Key(Key.TEXT, b, b, null, 2.5f, false));
        r4.add(Key.fn(Key.LEFT, null, 1f));
        r4.add(Key.fn(Key.RIGHT, null, 1f));
        rows.add(r4);
        return rows;
    }

    private static String caseOf(String s, boolean upper) {
        return upper ? s.toUpperCase(java.util.Locale.ROOT) : s;
    }
}
