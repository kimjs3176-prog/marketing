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
    }

    private static final int[] LEFT = {Icons.EMOJI, Icons.CLIPBOARD, Icons.EDIT};
    private static final int[] RIGHT = {Icons.SETTINGS, Icons.HIDE};

    private final float dp;
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private KbTheme theme = KbTheme.LIGHT;
    private Listener listener;
    private int active;      // 열려 있는 패널의 아이콘 (0 = 없음)
    private int pressed;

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
        float s = slot(), pad = 8 * dp, cy = getHeight() / 2f, size = 21 * dp;
        for (int i = 0; i < LEFT.length; i++) {
            drawSlot(c, LEFT[i], pad + i * s + s / 2f, cy, size);
        }
        for (int i = 0; i < RIGHT.length; i++) {
            float right = getWidth() - pad - (RIGHT.length - 1 - i) * s;
            drawSlot(c, RIGHT[i], right - s / 2f, cy, size);
        }
    }

    private void drawSlot(Canvas c, int icon, float cx, float cy, float size) {
        boolean on = icon == active;
        if (on || icon == pressed) {
            fill.setColor(on ? (theme.accent & 0x00FFFFFF) | 0x33000000 : theme.keyPressed);
            float r = 18 * dp;
            c.drawRoundRect(cx - r * 1.3f, cy - r, cx + r * 1.3f, cy + r, r, r, fill);
        }
        int color = on ? theme.accent : theme.subText;
        // 패널이 열려 있으면 그 자리 아이콘을 '키보드로 돌아가기'로 바꾼다
        Icons.draw(c, on ? Icons.KEYBOARD : icon, cx, cy, size, color);
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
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
