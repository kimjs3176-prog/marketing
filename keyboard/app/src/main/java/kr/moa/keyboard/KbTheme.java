package kr.moa.keyboard;

/** 키보드 색 묶음 (라이트/다크) */
public final class KbTheme {
    public final boolean dark;
    public final int background;   // 키보드 바탕
    public final int key;          // 글자 키
    public final int keyPressed;
    public final int funcKey;      // 기능 키(⇧, ⌫, ↵ …)
    public final int funcPressed;
    public final int text;
    public final int subText;      // 길게 누름 힌트, 스페이스 언어 표시
    public final int accent;       // 강조(엔터, 켜진 쉬프트)
    public final int accentText;
    public final int keyShadow;

    private KbTheme(boolean dark, int background, int key, int keyPressed, int funcKey, int funcPressed,
                    int text, int subText, int accent, int accentText, int keyShadow) {
        this.dark = dark;
        this.background = background;
        this.key = key;
        this.keyPressed = keyPressed;
        this.funcKey = funcKey;
        this.funcPressed = funcPressed;
        this.text = text;
        this.subText = subText;
        this.accent = accent;
        this.accentText = accentText;
        this.keyShadow = keyShadow;
    }

    public static final KbTheme LIGHT = new KbTheme(false,
            0xFFE9EBEF, 0xFFFFFFFF, 0xFFD5D9E0, 0xFFD3D7DE, 0xFFBFC4CC,
            0xFF1C1C1E, 0xFF8A8F98, 0xFF2F6FED, 0xFFFFFFFF, 0x22000000);

    public static final KbTheme DARK = new KbTheme(true,
            0xFF1A1B1E, 0xFF3B3D42, 0xFF55585E, 0xFF2A2C30, 0xFF44474C,
            0xFFF2F2F4, 0xFF9A9EA6, 0xFF4C8BF5, 0xFFFFFFFF, 0x55000000);
}
