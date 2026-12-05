package kr.moa.keyboard;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.Handler;
import android.os.Looper;
import android.util.SparseArray;
import android.view.MotionEvent;
import android.view.View;

import java.util.Collections;
import java.util.List;

/** 자판을 직접 그리고 터치를 처리하는 뷰 */
public final class KeyboardView extends View {

    public interface Listener {
        /** 키를 눌렀다 뗌(또는 반복) */
        void onKey(Key key);

        /** 길게 누름. 처리했으면 true (그 키는 뗄 때 입력되지 않음) */
        boolean onLongPress(Key key);

        /** 스페이스바를 옆으로 밀어 커서 이동. steps 음수 = 왼쪽 */
        void onSpaceSwipe(int steps);

        /** 손가락이 닿는 순간(소리·진동) */
        void onPressFeedback(Key key);

        /** 두 키 경계를 눌렀을 때: 단어가 되는 쪽이 alt 면 true */
        boolean preferAlt(Key primary, Key alt);

        /** ⇧ 에서 손을 뗌 */
        void onShiftReleased();

        /** ⌫ 를 누른 채 왼쪽으로 밂: 커서 앞 단어 words 개를 선택해 보여 준다 */
        void onDeleteSwipe(int words);

        /** ⌫ 밀기를 끝냄(손을 뗌): 선택한 만큼 지운다 */
        void onDeleteSwipeEnd();
    }

    private boolean deleteSwipe = true;

    public void setDeleteSwipe(boolean on) {
        deleteSwipe = on;
    }

    private long longPressMs = 450;
    // 손버릇 보정: 평소 키 가운데에서 얼마나 벗어나 누르는지(키 폭·높이 단위)
    private float biasX, biasY;
    private boolean learnBias = true;
    private int biasSamples;
    private float unitW = 1;   // 자판 1칸 폭(px)
    private static final long REPEAT_START_MS = 400;
    private static final long REPEAT_MS = 50;

    private final float dp;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rect = new RectF();

    private Listener listener;
    private List<List<Key>> rows = Collections.emptyList();
    private KbTheme theme = KbTheme.LIGHT;
    private float rowHeight;
    private int shiftState;          // 0 꺼짐, 1 한 번, 2 고정
    private String spaceLabel = "";
    private String enterLabel;       // null 이면 아이콘
    private int enterIcon = Icons.ENTER;
    private int laidOutWidth = -1;

    /** 화면에 닿아 있는 손가락 */
    private static final class Pointer {
        Key key;
        boolean done;        // 이미 입력함
        boolean longFired;   // 길게 누름으로 처리함
        boolean swiping;     // 스페이스바 커서 이동 중
        float downX, lastX;
        Runnable pending;
        boolean delSwipe;    // ⌫ 를 밀어 단어 선택 중
        int delWords;
        Key alt;             // 경계를 눌렀을 때 다른 후보
    }

    private final SparseArray<Pointer> pointers = new SparseArray<>();

    public KeyboardView(Context context) {
        super(context);
        dp = context.getResources().getDisplayMetrics().density;
        text.setTextAlign(Paint.Align.CENTER);
        rowHeight = 56 * dp;
        setPadding((int) (4 * dp), (int) (4 * dp), (int) (4 * dp), (int) (6 * dp));
    }

    public void setLongPressMs(long ms) {
        longPressMs = ms;
    }

    /** 저장해 둔 손버릇 보정값을 넣는다 */
    public void setTouchBias(float bx, float by, boolean learn) {
        biasX = clampBias(bx);
        biasY = clampBias(by);
        learnBias = learn;
        if (!learn) {
            biasX = 0;
            biasY = 0;
        }
    }

    public float getBiasX() {
        return biasX;
    }

    public float getBiasY() {
        return biasY;
    }

    public int takeBiasSamples() {
        int n = biasSamples;
        biasSamples = 0;
        return n;
    }

    private static float clampBias(float v) {
        return Math.max(-0.3f, Math.min(0.3f, v));
    }

    public void setListener(Listener l) {
        listener = l;
    }

    public void setTheme(KbTheme t) {
        theme = t;
        invalidate();
    }

    public void setRowHeight(float px) {
        if (px != rowHeight) {
            rowHeight = px;
            laidOutWidth = -1;
            requestLayout();
        }
    }

    public void setRows(List<List<Key>> r) {
        boolean sizeChanged = r.size() != rows.size();
        rows = r;
        laidOutWidth = -1;
        if (sizeChanged) {
            clearPointers();
            requestLayout();
        } else if (getWidth() > 0) {
            // 누르고 있는 손가락은 같은 자리의 새 키로 옮긴다(반복 삭제가 끊기지 않게)
            layoutKeys();
            for (int i = 0; i < pointers.size(); i++) {
                Pointer p = pointers.valueAt(i);
                Key nk = keyAt(p.key.x + p.key.w / 2f, p.key.y + p.key.h / 2f);
                if (nk != null) p.key = nk;
            }
        }
        invalidate();
    }

    public void setShiftState(int s) {
        shiftState = s;
        invalidate();
    }

    public void setSpaceLabel(String s) {
        spaceLabel = s;
        invalidate();
    }

    public void setEnter(String label, int icon) {
        enterLabel = label;
        enterIcon = icon;
        invalidate();
    }

    @Override
    protected void onMeasure(int widthSpec, int heightSpec) {
        int w = MeasureSpec.getSize(widthSpec);
        int h = (int) (rows.size() * rowHeight) + getPaddingTop() + getPaddingBottom();
        setMeasuredDimension(w, h);
    }

    private void layoutKeys() {
        int width = getWidth();
        if (width == laidOutWidth) return;
        laidOutWidth = width;
        float avail = width - getPaddingLeft() - getPaddingRight();
        float units = 0;
        for (List<Key> row : rows) {
            float sum = 0;
            for (Key k : row) sum += k.width;
            units = Math.max(units, sum);
        }
        float unit = avail / (units > 0 ? units : Layouts.UNITS);
        unitW = unit;
        float y = getPaddingTop();
        for (List<Key> row : rows) {
            float x = getPaddingLeft();
            for (Key k : row) {
                k.x = x;
                k.y = y;
                k.w = k.width * unit;
                k.h = rowHeight;
                x += k.w;
            }
            y += rowHeight;
        }
    }

    // ───────────────────────── 그리기 ─────────────────────────

    @Override
    protected void onDraw(Canvas c) {
        layoutKeys();
        c.drawColor(theme.background);
        float gx = 3 * dp, gy = 4 * dp, radius = 7 * dp;
        for (List<Key> row : rows) {
            for (Key k : row) {
                if (k.code == Key.GAP) continue;
                Pointer p = pointerOn(k);
                boolean pressed = p != null;
                boolean longShown = p != null && p.longFired;

                int bg;
                if (k.code == Key.ENTER) {
                    bg = pressed ? darken(theme.accent) : theme.accent;
                } else if (k.func) {
                    bg = pressed ? theme.funcPressed : theme.funcKey;
                } else {
                    bg = pressed ? theme.keyPressed : theme.key;
                }
                if (longShown) bg = theme.accent;

                rect.set(k.x + gx, k.y + gy, k.x + k.w - gx, k.y + k.h - gy);
                if (!theme.dark) {
                    fill.setColor(theme.keyShadow);
                    rect.offset(0, 1.2f * dp);
                    c.drawRoundRect(rect, radius, radius, fill);
                    rect.offset(0, -1.2f * dp);
                }
                fill.setColor(bg);
                c.drawRoundRect(rect, radius, radius, fill);

                float cx = rect.centerX(), cy = rect.centerY();
                if (longShown && k.hint != null) {
                    drawText(c, k.hint, cx, cy, rowHeight * 0.4f, theme.accentText, false);
                    continue;
                }
                drawKeyFace(c, k, cx, cy);
            }
        }
    }

    private void drawKeyFace(Canvas c, Key k, float cx, float cy) {
        float icon = rowHeight * 0.36f;
        switch (k.code) {
            case Key.DELETE:
                Icons.draw(c, Icons.BACKSPACE, cx, cy, icon, theme.text);
                return;
            case Key.SHIFT: {
                int type = shiftState == 0 ? Icons.SHIFT : shiftState == 1 ? Icons.SHIFT_ON : Icons.SHIFT_LOCK;
                Icons.draw(c, type, cx, cy, icon, shiftState == 0 ? theme.text : theme.accent);
                return;
            }
            case Key.ENTER:
                if (enterLabel != null) {
                    drawText(c, enterLabel, cx, cy, rowHeight * 0.27f, theme.accentText, true);
                } else {
                    Icons.draw(c, enterIcon, cx, cy, icon, theme.accentText);
                }
                return;
            case Key.EMOJI:
                Icons.draw(c, Icons.EMOJI, cx, cy, icon, theme.text);
                return;
            case Key.LEFT:
                Icons.draw(c, Icons.LEFT, cx, cy, icon * 0.8f, theme.text);
                return;
            case Key.RIGHT:
                Icons.draw(c, Icons.RIGHT, cx, cy, icon * 0.8f, theme.text);
                return;
            case Key.SPACE:
                drawText(c, spaceLabel, cx, cy, rowHeight * 0.24f, theme.subText, false);
                return;
            default:
                break;
        }
        if (k.label == null) return;
        boolean small = k.func || k.label.length() > 1;
        float size = k.code == Key.CJI ? rowHeight * (k.label.equals("ㆍ") ? 0.7f : 0.48f) : small ? rowHeight * 0.27f : rowHeight * 0.4f;
        drawText(c, k.label, cx, cy, size, theme.text, k.func);
        if (k.hint != null) {
            text.setTypeface(Typeface.DEFAULT);
            boolean jamo = k.hint.length() == 1 && HangulComposer.isJamo(k.hint.charAt(0));
            text.setTextSize(rowHeight * (jamo ? 0.26f : 0.19f));   // 한글 자모는 작게 보여서 더 크게
            text.setColor(theme.subText);
            float hx = cx + (k.w / 2f) - 3 * dp - rowHeight * (jamo ? 0.21f : 0.17f);
            float hy = k.y + 4 * dp + rowHeight * (jamo ? 0.29f : 0.25f);
            c.drawText(k.hint, hx, hy, text);
        }
        if (k.sub != null) {   // 영문 키의 같은 자리 한글 (오른쪽 아래)
            text.setTypeface(Typeface.DEFAULT);
            text.setTextSize(rowHeight * 0.27f);
            text.setColor(theme.subText);
            float sx = cx + (k.w / 2f) - 3 * dp - rowHeight * 0.21f;
            float sy = k.y + k.h - 4 * dp - rowHeight * 0.12f;
            c.drawText(k.sub, sx, sy, text);
        }
    }

    private void drawText(Canvas c, String s, float cx, float cy, float size, int color, boolean bold) {
        text.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        text.setTextSize(size);
        text.setColor(color);
        Paint.FontMetrics fm = text.getFontMetrics();
        c.drawText(s, cx, cy - (fm.ascent + fm.descent) / 2f, text);
    }

    private static int darken(int color) {
        int a = color >>> 24, r = (color >> 16) & 0xFF, g = (color >> 8) & 0xFF, b = color & 0xFF;
        return (a << 24) | ((int) (r * 0.82f) << 16) | ((int) (g * 0.82f) << 8) | (int) (b * 0.82f);
    }

    private Pointer pointerOn(Key k) {
        for (int i = 0; i < pointers.size(); i++) {
            Pointer p = pointers.valueAt(i);
            if (p.key == k && !p.swiping) return p;
        }
        return null;
    }

    // ───────────────────────── 터치 ─────────────────────────

    private Key keyAt(float x, float y) {
        layoutKeys();
        if (rows.isEmpty()) return null;
        int r = (int) ((y - getPaddingTop()) / rowHeight);
        r = Math.max(0, Math.min(rows.size() - 1, r));
        Key best = null;
        float bestD = Float.MAX_VALUE;
        for (Key k : rows.get(r)) {
            if (k.code == Key.GAP) continue;
            float d = x < k.x ? k.x - x : (x > k.x + k.w ? x - (k.x + k.w) : 0);
            if (d < bestD) {
                bestD = d;
                best = k;
            }
        }
        return best;
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        int action = e.getActionMasked();
        switch (action) {
            case MotionEvent.ACTION_DOWN:
            case MotionEvent.ACTION_POINTER_DOWN: {
                int idx = e.getActionIndex();
                down(e.getPointerId(idx), e.getX(idx), e.getY(idx));
                break;
            }
            case MotionEvent.ACTION_MOVE:
                for (int i = 0; i < e.getPointerCount(); i++) {
                    move(e.getPointerId(i), e.getX(i), e.getY(i));
                }
                break;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_POINTER_UP: {
                int idx = e.getActionIndex();
                up(e.getPointerId(idx));
                break;
            }
            case MotionEvent.ACTION_CANCEL:
                clearPointers();
                break;
            default:
                break;
        }
        invalidate();
        return true;
    }

    /** 글자 키(한 글자)인가 — 보정·경계 판단은 글자 키에만 */
    private static boolean isLetterKey(Key k) {
        return k != null && k.code == Key.TEXT && k.label != null && k.label.length() == 1
                && Character.isLetter(k.label.charAt(0));
    }

    private void down(int id, float rawX, float rawY) {
        Key first = keyAt(rawX, rawY);
        if (first == null) return;
        // 손버릇만큼 옮긴 자리로 키를 고른다. 옮긴 자리가 글자 키일 때만 따른다
        float x = rawX - biasX * unitW, y = rawY - biasY * rowHeight;
        Key k = keyAt(x, y);
        if (!isLetterKey(k)) {
            k = first;
            x = rawX;
            y = rawY;
        }
        // 빠르게 칠 때: 아직 떼지 않은 다른 키는 먼저 입력해 순서를 지킨다
        for (int i = 0; i < pointers.size(); i++) {
            Pointer o = pointers.valueAt(i);
            if (!o.done && !o.longFired && !o.swiping && !o.delSwipe) {
                cancelPending(o);
                o.done = true;
                fireTap(o);
            }
        }
        Pointer p = new Pointer();
        p.key = k;
        p.downX = p.lastX = rawX;
        p.alt = isLetterKey(k) ? ambiguousNeighbor(k, x, y) : null;
        pointers.put(id, p);
        if (learnBias && isLetterKey(k)) {
            // 키 가운데에서 벗어난 정도를 조금씩 평균 낸다
            float dx = (rawX - (k.x + k.w / 2f)) / k.w;
            float dy = (rawY - (k.y + k.h / 2f)) / k.h;
            if (Math.abs(dx) < 0.7f && Math.abs(dy) < 0.7f) {
                biasX = clampBias(biasX + (dx - biasX) * 0.02f);
                biasY = clampBias(biasY + (dy - biasY) * 0.02f);
                biasSamples++;
            }
        }
        if (listener != null) listener.onPressFeedback(k);

        if (k.code == Key.SHIFT) {
            p.done = true;
            fire(k);
        } else if (k.code == Key.DELETE && deleteSwipe) {
            // 밀어서 지우기를 쓰려면 누르는 순간 지우지 않는다: 뗄 때 한 번, 길게 누르면 반복
            p.pending = () -> {
                p.done = true;
                fire(p.key);
                scheduleRepeat(p, REPEAT_MS);
            };
            handler.postDelayed(p.pending, REPEAT_START_MS);
        } else if (k.repeatable()) {
            p.done = true;
            fire(k);
            scheduleRepeat(p, REPEAT_START_MS);
        } else {
            scheduleLongPress(p);
        }
    }

    private void move(int id, float x, float y) {
        Pointer p = pointers.get(id);
        if (p == null || p.done || p.longFired) return;
        if (p.key.code == Key.DELETE && deleteSwipe) {
            float dx = p.downX - x;
            if (!p.delSwipe && dx > 18 * dp) {
                p.delSwipe = true;
                cancelPending(p);
            }
            if (p.delSwipe) {
                int n = Math.max(0, (int) ((dx - 18 * dp) / Math.max(20 * dp, unitW * 0.7f)) + 1);
                if (dx < 18 * dp) n = 0;
                if (n != p.delWords) {
                    p.delWords = n;
                    if (listener != null) listener.onDeleteSwipe(n);
                }
            }
            return;
        }
        if (p.key.code == Key.SPACE) {
            float step = 12 * dp;
            if (!p.swiping && Math.abs(x - p.downX) > 18 * dp) {
                p.swiping = true;
                p.lastX = x;
                cancelPending(p);
            }
            if (p.swiping) {
                int steps = (int) ((x - p.lastX) / step);
                if (steps != 0 && listener != null) {
                    listener.onSpaceSwipe(steps);
                    p.lastX += steps * step;
                }
            }
            return;
        }
        // 글자 키는 처음 닿은 자리의 키로 정한다(누르는 동안 손가락이 조금 굴러도 바뀌지 않음)
    }

    /** ⇧ 를 누르고 있는 중인가 (누른 채 다른 키 치기) */
    public boolean isShiftHeld() {
        for (int i = 0; i < pointers.size(); i++) {
            if (pointers.valueAt(i).key.code == Key.SHIFT) return true;
        }
        return false;
    }

    private void up(int id) {
        Pointer p = pointers.get(id);
        if (p == null) return;
        cancelPending(p);
        pointers.remove(id);
        if (p.key.code == Key.SHIFT && listener != null) {
            listener.onShiftReleased();
            return;
        }
        if (p.delSwipe) {
            if (listener != null) listener.onDeleteSwipeEnd();
            return;
        }
        if (!p.done && !p.longFired && !p.swiping) fireTap(p);
    }

    /** 경계를 누른 탭이면 단어가 되는 쪽을 고른다 */
    private void fireTap(Pointer p) {
        if (p.alt != null && listener != null && listener.preferAlt(p.key, p.alt)) {
            fire(p.alt);
        } else {
            fire(p.key);
        }
    }

    /** (x, y) 가 k 와 이웃 글자 키의 경계 가까이면 그 이웃을 돌려준다 */
    private Key ambiguousNeighbor(Key k, float x, float y) {
        float dk = normDist(k, x, y);
        Key best = null;
        float bestD = Float.MAX_VALUE;
        for (List<Key> row : rows) {
            for (Key o : row) {
                if (o == k || !isLetterKey(o)) continue;
                float d = normDist(o, x, y);
                if (d < bestD) {
                    bestD = d;
                    best = o;
                }
            }
        }
        return best != null && bestD - dk < 0.25f ? best : null;
    }

    private static float normDist(Key k, float x, float y) {
        float dx = (x - (k.x + k.w / 2f)) / k.w;
        float dy = (y - (k.y + k.h / 2f)) / k.h;
        return (float) Math.sqrt(dx * dx + dy * dy);
    }

    private void fire(Key k) {
        if (listener != null) listener.onKey(k);
    }

    private void scheduleLongPress(Pointer p) {
        p.pending = () -> {
            p.pending = null;
            if (listener != null && listener.onLongPress(p.key)) {
                p.longFired = true;
                invalidate();
            }
        };
        handler.postDelayed(p.pending, longPressMs);
    }

    private void scheduleRepeat(Pointer p, long delay) {
        p.pending = () -> {
            fire(p.key);
            scheduleRepeat(p, REPEAT_MS);
        };
        handler.postDelayed(p.pending, delay);
    }

    private void cancelPending(Pointer p) {
        if (p.pending != null) {
            handler.removeCallbacks(p.pending);
            p.pending = null;
        }
    }

    private void clearPointers() {
        for (int i = 0; i < pointers.size(); i++) {
            Pointer p = pointers.valueAt(i);
            cancelPending(p);
            if (p.delSwipe && listener != null) listener.onDeleteSwipe(0);   // 선택만 풀고 지우지 않음
        }
        pointers.clear();
    }

    @Override
    protected void onDetachedFromWindow() {
        super.onDetachedFromWindow();
        clearPointers();
    }
}
