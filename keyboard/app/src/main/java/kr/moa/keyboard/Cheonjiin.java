package kr.moa.keyboard;

/**
 * 천지인 자판.
 * - 자음 키를 거듭 누르면 ㄱ → ㅋ → ㄲ 처럼 바뀐다. 같은 자음을 두 번 쓰려면 스페이스로 끊는다.
 * - 모음은 ㅣ ㆍ ㅡ 획을 차례로 눌러 만든다 (ㅣㆍ = ㅏ, ㆍㅣ = ㅓ, ㆍㅡ = ㅗ, ㅡㆍ = ㅜ …).
 * 한 번에 바뀌는 글자를 처음부터 다시 조합할 수 있게, 누르기 시작한 때의 조합 상태(base)를 저장해 둔다.
 */
public final class Cheonjiin {

    public static final char DOT = 'ㆍ';
    public static final char DOT2 = '‥';   // ㆍ 두 번 (화면 표시용)

    private static final String[] CYCLES = {"ㄱㅋㄲ", "ㄴㄹ", "ㄷㅌㄸ", "ㅂㅍㅃ", "ㅅㅎㅆ", "ㅈㅊㅉ", "ㅇㅁ"};

    /** (지금 모음, 획) → 새 모음. 지금 모음 '0' = 없음 */
    private static final String[] VOWEL_RULES = {
            "0ㅣㅣ", "ㆍㅣㅓ", "‥ㅣㅕ", "ㅏㅣㅐ", "ㅑㅣㅒ", "ㅓㅣㅔ", "ㅕㅣㅖ", "ㅗㅣㅚ", "ㅜㅣㅟ", "ㅡㅣㅢ",
            "ㅘㅣㅙ", "ㅠㅣㅝ", "ㅝㅣㅞ",
            "0ㆍㆍ", "ㆍㆍ‥", "ㅣㆍㅏ", "ㅏㆍㅑ", "ㅡㆍㅜ", "ㅜㆍㅠ", "ㅚㆍㅘ",
            "0ㅡㅡ", "ㆍㅡㅗ", "‥ㅡㅛ",
    };

    private final HangulComposer hangul;

    private static final int NONE = 0, CONS = 1, VOWEL = 2;
    private int seq = NONE;        // 지금 이어서 누르는 중인 것
    private Object base;           // 이번 글자를 누르기 시작할 때의 조합 상태
    private String held = "";      // 이번 글자 때문에 확정됐지만 아직 바뀔 수 있는 글
    private int consKey = -1, consIdx;
    private char vowel;            // 지금까지 만든 모음(ㆍ, ‥ 포함)

    public Cheonjiin(HangulComposer hangul) {
        this.hangul = hangul;
    }

    public boolean isActive() {
        return seq != NONE || hangul.isComposing() || !held.isEmpty();
    }

    /** 화면에 밑줄로 보일 글 */
    public String composing() {
        String dot = seq == VOWEL && (vowel == DOT || vowel == DOT2) ? String.valueOf(vowel) : "";
        return held + hangul.composing() + dot;
    }

    /**
     * 천지인 키 하나.
     *
     * @param key 자음 키는 첫 자음(ㄱ, ㄴ, ㄷ, ㅂ, ㅅ, ㅈ, ㅇ), 모음 키는 ㅣ / ㆍ / ㅡ
     * @return 지금 확정할 글
     */
    public String press(char key) {
        if (key == 'ㅣ' || key == DOT || key == 'ㅡ') return vowelStroke(key);
        int k = cycleOf(key);
        if (k < 0) return "";
        if (seq == CONS && consKey == k) {
            consIdx = (consIdx + 1) % CYCLES[k].length();
            hangul.restore(base);
            held = hangul.input(CYCLES[k].charAt(consIdx));
            return "";
        }
        String out = startSeq(CONS);
        consKey = k;
        consIdx = 0;
        held = hangul.input(CYCLES[k].charAt(0));
        return out;
    }

    private String vowelStroke(char stroke) {
        char cur = seq == VOWEL ? vowel : '0';
        char next = rule(cur, stroke);
        String out = "";
        if (next == 0) {              // 이어지지 않음 → 새 모음 시작
            out = startSeq(VOWEL);
            next = rule('0', stroke);
        } else if (seq != VOWEL) {
            out = startSeq(VOWEL);
        }
        vowel = next;
        hangul.restore(base);
        held = "";
        if (next != DOT && next != DOT2) held = hangul.input(next);
        return out;
    }

    /** 새 글자 누르기를 시작: 앞 글자의 held 를 확정하고 지금 상태를 base 로 저장 */
    private String startSeq(int type) {
        String out = held;
        held = "";
        seq = type;
        base = hangul.save();
        return out;
    }

    /** 이어 누르기를 끊는다(스페이스). 끊을 것이 없었으면 false */
    public boolean breakCycle() {
        if (seq != CONS) return false;
        seq = NONE;
        return true;
    }

    /** 조합을 모두 끝내고 남은 글을 돌려준다(ㆍ 만 눌린 것은 버림) */
    public String finish() {
        String out = held + hangul.composing();
        held = "";
        seq = NONE;
        hangul.reset();
        return out;
    }

    /**
     * 지우기.
     *
     * @return 지금 확정할 글 (null 이면 지울 조합 글자가 없음 → 편집기에서 지움)
     */
    public String backspace() {
        if (seq == VOWEL && (vowel == DOT || vowel == DOT2)) {
            if (vowel == DOT2) {
                vowel = DOT;
            } else {
                seq = NONE;
            }
            return "";
        }
        String out = held;
        held = "";
        seq = NONE;
        if (hangul.backspace()) return out;
        return out.isEmpty() ? null : out;
    }

    public void reset() {
        held = "";
        seq = NONE;
        hangul.reset();
    }

    private static int cycleOf(char c) {
        for (int i = 0; i < CYCLES.length; i++) if (CYCLES[i].charAt(0) == c) return i;
        return -1;
    }

    private static char rule(char cur, char stroke) {
        for (String r : VOWEL_RULES) {
            if (r.charAt(0) == cur && r.charAt(1) == stroke) return r.charAt(2);
        }
        return 0;
    }
}
