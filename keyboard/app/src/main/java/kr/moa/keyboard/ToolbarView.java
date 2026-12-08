package kr.moa.keyboard;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;

/** 키보드 위쪽 도구 막대 */
public final class ToolbarView extends View {

    public interface Listener {
        void onToolbar(int icon);

        /** 추천 단어 칸(0~2)을 누름 */
        void onSuggestion(int index);

        /** 최근 복사한 글 버튼을 누름 */
        void onClipChip();

        /** 가운데 안내(새 버전 알림)를 누름 */
        void onStatusTap();
    }

    private static final int[] LEFT = {Icons.EMOJI, Icons.CLIPBOARD, Icons.EDIT};
    private static final int[] RIGHT = {Icons.FLOAT, Icons.SETTINGS, Icons.HIDE};

    private final float dp;
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private KbTheme theme = KbTheme.LIGHT;
    private Listener listener;
    private int active;      // 열려 있는 패널의 아이콘 (0 = 없음)
    private int pressed;
    private String[] words;        // 추천 단어 3칸 (null 이면 아이콘 표시)
    private boolean accentMiddle;  // 가운데 단어로 자동 수정될 예정
    private int pressedWord = -1;
    private String clipChip;       // 최근 복사한 글 (null 이면 숨김)
    private boolean chipPressed;
    private final android.graphics.RectF chipRect = new android.graphics.RectF();
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private String status;         // 외장 키보드: 지금 언어 안내 (null 이면 숨김)
    private boolean floatOn;       // 떠 있는 자판 켜짐 (아이콘 강조)
    private boolean statusTappable;   // 눌러서 동작하는 안내(새 버전)
    private final android.graphics.RectF statusRect = new android.graphics.RectF();
    private boolean statusPressed;

    /** 외장 키보드를 쓸 때 가운데에 보여 줄 안내 */
    public void setStatus(String s) {
        setStatus(s, false);
    }

    /** tappable 이면 강조색으로 그리고 누르면 onStatusTap */
    public void setStatus(String s, boolean tappable) {
        status = s;
        statusTappable = tappable;
        invalidate();
    }

    public void setFloating(boolean on) {
        floatOn = on;
        invalidate();
    }

    public ToolbarView(Context context) {
        super(context);
        dp = context.getResources().getDisplayMetrics().density;
    }

    public void setListener(Listener l) {
        listener = l;
    }

    public void setTheme(KbTheme t) {
        theme = t;
        invalidate();
    }

    /** 추천 단어 [입력한 그대로, 가장 좋은 것, 다음 것]. null 이면 아이콘으로 돌아감 */
    public void setSuggestions(String[] w, boolean accent) {
        words = w;
        accentMiddle = accent;
        invalidate();
    }

    /** 최근 복사한 글을 가운데 버튼으로 보여 준다(null 이면 숨김) */
    public void setClipChip(String s) {
        clipChip = s == null ? null : s.replace('\n', ' ').trim();
        if (clipChip != null && clipChip.isEmpty()) clipChip = null;
        invalidate();
    }

    private boolean showingWords() {
        return words != null && active == 0;
    }

    public void setActive(int icon) {
        active = icon;
        invalidate();
    }

    @Override
    protected void onMeasure(int w, int h) {
        setMeasuredDimension(MeasureSpec.getSize(w), (int) (44 * dp));
    }

    private float slot() {
        return 60 * dp;
    }

    private int iconAt(float x) {
        float s = slot(), pad = 8 * dp;
        for (int i = 0; i < LEFT.length; i++) {
            if (x >= pad + i * s && x < pad + (i + 1) * s) return LEFT[i];
        }
        for (int i = 0; i < RIGHT.length; i++) {
            float right = getWidth() - pad - (RIGHT.length - 1 - i) * s;
            if (x >= right - s && x < right) return RIGHT[i];
        }
        return 0;
    }

    @Override
    protected void onDraw(Canvas c) {
        c.drawColor(theme.background);
        if (showingWords()) {
            drawWords(c);
            return;
        }
        float s = slot(), pad = 8 * dp, cy = getHeight() / 2f, size = 21 * dp;
        for (int i = 0; i < LEFT.length; i++) {
            drawSlot(c, LEFT[i], pad + i * s + s / 2f, cy, size);
        }
        for (int i = 0; i < RIGHT.length; i++) {
            float right = getWidth() - pad - (RIGHT.length - 1 - i) * s;
            drawSlot(c, RIGHT[i], right - s / 2f, cy, size);
        }
        float l = pad + LEFT.length * s + 8 * dp, r = getWidth() - pad - RIGHT.length * s - 8 * dp;
        drawClipChip(c, l, r, cy);
        statusRect.setEmpty();
        if (chipRect.isEmpty() && status != null && active == 0) {
            text.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            text.setTextSize(15 * dp);
            text.setTextAlign(Paint.Align.CENTER);
            String shown = android.text.TextUtils.ellipsize(status, new android.text.TextPaint(text), r - l - 24 * dp,
                    android.text.TextUtils.TruncateAt.END).toString();
            if (statusTappable) {
                float w = text.measureText(shown) + 24 * dp, h = 32 * dp, cx = (l + r) / 2f;
                statusRect.set(cx - w / 2f, cy - h / 2f, cx + w / 2f, cy + h / 2f);
                fill.setColor(statusPressed ? theme.keyPressed : theme.key);
                c.drawRoundRect(statusRect, h / 2f, h / 2f, fill);
            }
            text.setColor(statusTappable ? theme.accent : theme.subText);
            Paint.FontMetrics fm = text.getFontMetrics();
            c.drawText(shown, (l + r) / 2f, cy - (fm.ascent + fm.descent) / 2f, text);
        }
    }

    private void drawClipChip(Canvas c, float left, float right, float cy) {
        chipRect.setEmpty();
        if (clipChip == null || active != 0) return;
        float maxW = Math.min(right - left, 420 * dp);
        if (maxW < 80 * dp) return;
        text.setTypeface(android.graphics.Typeface.DEFAULT);
        text.setTextSize(15 * dp);
        text.setTextAlign(Paint.Align.LEFT);
        float icon = 16 * dp, padX = 12 * dp, gap = 8 * dp;
        String shown = android.text.TextUtils.ellipsize(clipChip, new android.text.TextPaint(text),
                maxW - padX * 2 - icon - gap, android.text.TextUtils.TruncateAt.END).toString();
        float w = padX * 2 + icon + gap + text.measureText(shown);
        float cx = (left + right) / 2f;
        float h = 32 * dp;
        chipRect.set(cx - w / 2f, cy - h / 2f, cx + w / 2f, cy + h / 2f);
        fill.setColor(chipPressed ? theme.keyPressed : theme.key);
        c.drawRoundRect(chipRect, h / 2f, h / 2f, fill);
        Icons.draw(c, Icons.CLIPBOARD, chipRect.left + padX + icon / 2f, cy, icon, theme.accent);
        text.setColor(theme.text);
        Paint.FontMetrics fm = text.getFontMetrics();
        c.drawText(shown, chipRect.left + padX + icon + gap, cy - (fm.ascent + fm.descent) / 2f, text);
    }

    private void drawWords(Canvas c) {
        float w = getWidth() / 3f, h = getHeight();
        text.setTextAlign(Paint.Align.CENTER);
        for (int i = 0; i < 3; i++) {
            if (i == pressedWord && !words[i].isEmpty()) {
                fill.setColor(theme.keyPressed);
                c.drawRect(i * w, 0, (i + 1) * w, h, fill);
            }
            if (i > 0) {
                fill.setColor(theme.subText & 0x55FFFFFF);
                c.drawRect(i * w - dp / 2, h * 0.28f, i * w + dp / 2, h * 0.72f, fill);
            }
            String s = words[i].replace('\n', ' ');
            if (s.isEmpty()) continue;
            boolean mid = i == 1;
            text.setTypeface(mid ? android.graphics.Typeface.DEFAULT_BOLD : android.graphics.Typeface.DEFAULT);
            text.setTextSize(17 * dp);
            text.setColor(mid && accentMiddle ? theme.accent : i == 0 ? theme.subText : theme.text);
            String shown = android.text.TextUtils.ellipsize(s, new android.text.TextPaint(text), w - 16 * dp,
                    android.text.TextUtils.TruncateAt.END).toString();
            Paint.FontMetrics fm = text.getFontMetrics();
            c.drawText(shown, i * w + w / 2f, h / 2f - (fm.ascent + fm.descent) / 2f, text);
        }
    }

    private void drawSlot(Canvas c, int icon, float cx, float cy, float size) {
        boolean on = icon == active || (icon == Icons.FLOAT && floatOn);
        if (on || icon == pressed) {
            fill.setColor(on ? (theme.accent & 0x00FFFFFF) | 0x33000000 : theme.keyPressed);
            float r = 18 * dp;
            c.drawRoundRect(cx - r * 1.3f, cy - r, cx + r * 1.3f, cy + r, r, r, fill);
        }
        int color = on ? theme.accent : theme.subText;
        // 패널이 열려 있으면 그 자리 아이콘을 '키보드로 돌아가기'로 바꾼다
        Icons.draw(c, on && icon != Icons.FLOAT ? Icons.KEYBOARD : icon, cx, cy, size, color);
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        if (showingWords()) {
            int idx = Math.max(0, Math.min(2, (int) (e.getX() / (getWidth() / 3f))));
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    pressedWord = idx;
                    break;
                case MotionEvent.ACTION_UP:
                    if (idx == pressedWord && listener != null && words != null && !words[idx].isEmpty()) {
                        pressedWord = -1;
                        listener.onSuggestion(idx);
                    }
                    pressedWord = -1;
                    break;
                case MotionEvent.ACTION_CANCEL:
                    pressedWord = -1;
                    break;
                default:
                    break;
            }
            invalidate();
            return true;
        }
        if (!chipRect.isEmpty() && (chipPressed || e.getActionMasked() == MotionEvent.ACTION_DOWN)) {
            boolean inside = chipRect.contains(e.getX(), e.getY());
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    if (inside) {
                        chipPressed = true;
                        invalidate();
                        return true;
                    }
                    break;
                case MotionEvent.ACTION_UP:
                    chipPressed = false;
                    invalidate();
                    if (inside && listener != null) listener.onClipChip();
                    return true;
                case MotionEvent.ACTION_CANCEL:
                    chipPressed = false;
                    invalidate();
                    return true;
                default:
                    return true;
            }
        }
        if (!statusRect.isEmpty() && (statusPressed || e.getActionMasked() == MotionEvent.ACTION_DOWN)) {
            boolean inside = statusRect.contains(e.getX(), e.getY());
            int a = e.getActionMasked();
            if (a == MotionEvent.ACTION_DOWN && inside) {
                statusPressed = true;
                invalidate();
                return true;
            }
            if (statusPressed) {
                if (a == MotionEvent.ACTION_UP || a == MotionEvent.ACTION_CANCEL) {
                    statusPressed = false;
                    invalidate();
                    if (a == MotionEvent.ACTION_UP && inside && listener != null) listener.onStatusTap();
                }
                return true;
            }
        }
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                pressed = iconAt(e.getX());
                invalidate();
                return true;
            case MotionEvent.ACTION_UP:
                int icon = iconAt(e.getX());
                if (icon != 0 && icon == pressed && listener != null) listener.onToolbar(icon);
                pressed = 0;
                invalidate();
                return true;
            case MotionEvent.ACTION_CANCEL:
                pressed = 0;
                invalidate();
                return true;
            default:
                return true;
        }
    }
}
