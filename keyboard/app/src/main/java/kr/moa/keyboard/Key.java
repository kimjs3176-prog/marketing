package kr.moa.keyboard;

/** 키 하나 */
public final class Key {
    // 특수 키 코드
    public static final int SHIFT = -1;
    public static final int DELETE = -2;
    public static final int ENTER = -3;
    public static final int SYMBOL = -4;   // !#1 ↔ 문자
    public static final int LANG = -5;     // 한/영
    public static final int EMOJI = -6;
    public static final int PAGE = -7;     // 기호 1/2 ↔ 2/2
    public static final int LEFT = -8;
    public static final int RIGHT = -9;
    public static final int CJI = -10;     // 천지인 키 (text = 첫 자음 또는 ㅣ/ㆍ/ㅡ)
    public static final int PUNCT = -11;   // 천지인 . , ? ! 돌려 가며 입력
    public static final int GAP = -100;    // 보이지 않는 여백
    public static final int SPACE = ' ';
    public static final int TEXT = 0;      // text 를 그대로 입력

    public final int code;
    public final String label;
    public final String text;   // 입력할 글자
    public final String hint;   // 길게 누르면 입력할 글자 (오른쪽 위 작게 표시)
    public final float width;   // 단위 폭
    public final boolean func;  // 기능 키 색으로 그림

    /** 영문 키에 작게 보여 줄 같은 자리 한글 자모 (없으면 null) */
    public String sub;

    // 화면 좌표(KeyboardView 가 채움)
    public float x, y, w, h;

    public Key(int code, String label, String text, String hint, float width, boolean func) {
        this.code = code;
        this.label = label;
        this.text = text;
        this.hint = hint;
        this.width = width;
        this.func = func;
    }

    public static Key ch(String s, String hint) {
        return new Key(TEXT, s, s, hint, 1f, false);
    }

    public static Key fn(int code, String label, float width) {
        return new Key(code, label, null, null, width, true);
    }

    public boolean repeatable() {
        return code == DELETE || code == LEFT || code == RIGHT;
    }

    public boolean contains(float px, float py) {
        return px >= x && px < x + w && py >= y && py < y + h;
    }
}
