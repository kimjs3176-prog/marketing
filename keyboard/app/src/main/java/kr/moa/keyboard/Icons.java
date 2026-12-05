package kr.moa.keyboard;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;

/** 키보드와 도구 막대에 쓰는 선 아이콘. 크기 s 안에 중심 (cx, cy) 로 그린다. */
public final class Icons {
    public static final int BACKSPACE = 1;
    public static final int SHIFT = 2;
    public static final int SHIFT_ON = 3;
    public static final int SHIFT_LOCK = 4;
    public static final int ENTER = 5;
    public static final int SEARCH = 6;
    public static final int EMOJI = 7;
    public static final int LEFT = 8;
    public static final int RIGHT = 9;
    public static final int CLIPBOARD = 10;
    public static final int EDIT = 11;
    public static final int SETTINGS = 12;
    public static final int HIDE = 13;
    public static final int KEYBOARD = 14;
    public static final int UP = 15;
    public static final int DOWN = 16;
    public static final int FLOAT = 17;
    public static final int PIN = 18;

    private static final Path path = new Path();
    private static final RectF rect = new RectF();

    private Icons() {
    }

    public static void draw(Canvas c, int type, float cx, float cy, float s, int color) {
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(color);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2f, s * 0.085f));
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);
        float h = s / 2f;
        path.reset();
        switch (type) {
            case BACKSPACE: {
                float l = cx - h, r = cx + h, t = cy - h * 0.62f, b = cy + h * 0.62f;
                path.moveTo(l, cy);
                path.lineTo(l + h * 0.55f, t);
                path.lineTo(r, t);
                path.lineTo(r, b);
                path.lineTo(l + h * 0.55f, b);
                path.close();
                c.drawPath(path, p);
                float xc = cx + h * 0.2f, d = h * 0.28f;
                c.drawLine(xc - d, cy - d, xc + d, cy + d, p);
                c.drawLine(xc - d, cy + d, xc + d, cy - d, p);
                break;
            }
            case SHIFT:
            case SHIFT_ON:
            case SHIFT_LOCK: {
                float t = cy - h * 0.85f;
                float bodyB = type == SHIFT_LOCK ? cy + h * 0.35f : cy + h * 0.7f;
                path.moveTo(cx, t);
                path.lineTo(cx + h * 0.8f, cy - h * 0.05f);
                path.lineTo(cx + h * 0.38f, cy - h * 0.05f);
                path.lineTo(cx + h * 0.38f, bodyB);
                path.lineTo(cx - h * 0.38f, bodyB);
                path.lineTo(cx - h * 0.38f, cy - h * 0.05f);
                path.lineTo(cx - h * 0.8f, cy - h * 0.05f);
                path.close();
                if (type != SHIFT) {
                    Paint f = new Paint(p);
                    f.setStyle(Paint.Style.FILL_AND_STROKE);
                    c.drawPath(path, f);
                } else {
                    c.drawPath(path, p);
                }
                if (type == SHIFT_LOCK) {
                    c.drawLine(cx - h * 0.38f, cy + h * 0.75f, cx + h * 0.38f, cy + h * 0.75f, p);
                }
                break;
            }
            case ENTER: {
                float r = cx + h * 0.75f, l = cx - h * 0.75f, t = cy - h * 0.6f, b = cy + h * 0.3f;
                path.moveTo(r, t);
                path.lineTo(r, b);
                path.lineTo(l, b);
                c.drawPath(path, p);
                path.reset();
                float a = h * 0.38f;
                path.moveTo(l + a, b - a);
                path.lineTo(l, b);
                path.lineTo(l + a, b + a);
                c.drawPath(path, p);
                break;
            }
            case SEARCH: {
                float rr = h * 0.5f;
                c.drawCircle(cx - h * 0.15f, cy - h * 0.15f, rr, p);
                c.drawLine(cx + h * 0.22f, cy + h * 0.22f, cx + h * 0.75f, cy + h * 0.75f, p);
                break;
            }
            case EMOJI: {
                c.drawCircle(cx, cy, h * 0.8f, p);
                Paint f = new Paint(p);
                f.setStyle(Paint.Style.FILL);
                c.drawCircle(cx - h * 0.3f, cy - h * 0.2f, h * 0.1f, f);
                c.drawCircle(cx + h * 0.3f, cy - h * 0.2f, h * 0.1f, f);
                rect.set(cx - h * 0.42f, cy - h * 0.2f, cx + h * 0.42f, cy + h * 0.45f);
                c.drawArc(rect, 20, 140, false, p);
                break;
            }
            case LEFT:
            case RIGHT:
            case UP:
            case DOWN: {
                Paint f = new Paint(p);
                f.setStyle(Paint.Style.FILL_AND_STROKE);
                float a = h * 0.45f;
                if (type == LEFT) {
                    path.moveTo(cx - a, cy);
                    path.lineTo(cx + a * 0.6f, cy - a);
                    path.lineTo(cx + a * 0.6f, cy + a);
                } else if (type == RIGHT) {
                    path.moveTo(cx + a, cy);
                    path.lineTo(cx - a * 0.6f, cy - a);
                    path.lineTo(cx - a * 0.6f, cy + a);
                } else if (type == UP) {
                    path.moveTo(cx, cy - a);
                    path.lineTo(cx - a, cy + a * 0.6f);
                    path.lineTo(cx + a, cy + a * 0.6f);
                } else {
                    path.moveTo(cx, cy + a);
                    path.lineTo(cx - a, cy - a * 0.6f);
                    path.lineTo(cx + a, cy - a * 0.6f);
                }
                path.close();
                c.drawPath(path, f);
                break;
            }
            case CLIPBOARD: {
                rect.set(cx - h * 0.62f, cy - h * 0.65f, cx + h * 0.62f, cy + h * 0.85f);
                c.drawRoundRect(rect, h * 0.12f, h * 0.12f, p);
                rect.set(cx - h * 0.3f, cy - h * 0.85f, cx + h * 0.3f, cy - h * 0.48f);
                Paint f = new Paint(p);
                f.setStyle(Paint.Style.FILL_AND_STROKE);
                c.drawRoundRect(rect, h * 0.08f, h * 0.08f, f);
                c.drawLine(cx - h * 0.32f, cy, cx + h * 0.32f, cy, p);
                c.drawLine(cx - h * 0.32f, cy + h * 0.38f, cx + h * 0.15f, cy + h * 0.38f, p);
                break;
            }
            case EDIT: {
                // 텍스트 커서(I) 와 좌우 화살표
                c.drawLine(cx, cy - h * 0.75f, cx, cy + h * 0.75f, p);
                c.drawLine(cx - h * 0.22f, cy - h * 0.75f, cx + h * 0.22f, cy - h * 0.75f, p);
                c.drawLine(cx - h * 0.22f, cy + h * 0.75f, cx + h * 0.22f, cy + h * 0.75f, p);
                float a = h * 0.25f;
                path.moveTo(cx - h * 0.5f, cy - a);
                path.lineTo(cx - h * 0.85f, cy);
                path.lineTo(cx - h * 0.5f, cy + a);
                path.moveTo(cx + h * 0.5f, cy - a);
                path.lineTo(cx + h * 0.85f, cy);
                path.lineTo(cx + h * 0.5f, cy + a);
                c.drawPath(path, p);
                break;
            }
            case SETTINGS: {
                // 톱니바퀴
                float ro = h * 0.82f, ri = h * 0.58f;
                for (int i = 0; i < 8; i++) {
                    double ang = Math.PI * 2 * i / 8;
                    float x1 = cx + (float) Math.cos(ang) * ri, y1 = cy + (float) Math.sin(ang) * ri;
                    float x2 = cx + (float) Math.cos(ang) * ro, y2 = cy + (float) Math.sin(ang) * ro;
                    Paint t = new Paint(p);
                    t.setStrokeWidth(p.getStrokeWidth() * 1.9f);
                    t.setStrokeCap(Paint.Cap.BUTT);
                    c.drawLine(x1, y1, x2, y2, t);
                }
                c.drawCircle(cx, cy, ri, p);
                c.drawCircle(cx, cy, h * 0.22f, p);
                break;
            }
            case HIDE: {
                float a = h * 0.55f;
                path.moveTo(cx - a, cy - a * 0.4f);
                path.lineTo(cx, cy + a * 0.45f);
                path.lineTo(cx + a, cy - a * 0.4f);
                c.drawPath(path, p);
                break;
            }
            case KEYBOARD: {
                rect.set(cx - h * 0.9f, cy - h * 0.6f, cx + h * 0.9f, cy + h * 0.6f);
                c.drawRoundRect(rect, h * 0.15f, h * 0.15f, p);
                Paint f = new Paint(p);
                f.setStyle(Paint.Style.FILL);
                float d = h * 0.09f;
                for (int i = 0; i < 4; i++) {
                    float x = cx - h * 0.54f + i * h * 0.36f;
                    c.drawCircle(x, cy - h * 0.22f, d, f);
                    c.drawCircle(x, cy + h * 0.05f, d, f);
                }
                c.drawLine(cx - h * 0.4f, cy + h * 0.32f, cx + h * 0.4f, cy + h * 0.32f, p);
                break;
            }
            case FLOAT: {   // 바닥에서 떠 있는 작은 자판
                rect.set(cx - h * 0.75f, cy - h * 0.75f, cx + h * 0.75f, cy + h * 0.2f);
                c.drawRoundRect(rect, h * 0.15f, h * 0.15f, p);
                Paint f = new Paint(p);
                f.setStyle(Paint.Style.FILL);
                float d = h * 0.08f;
                for (int i = 0; i < 3; i++) c.drawCircle(cx - h * 0.4f + i * h * 0.4f, cy - h * 0.38f, d, f);
                c.drawLine(cx - h * 0.3f, cy - h * 0.12f, cx + h * 0.3f, cy - h * 0.12f, p);
                c.drawLine(cx - h * 0.9f, cy + h * 0.75f, cx + h * 0.9f, cy + h * 0.75f, p);
                break;
            }
            case PIN: {
                path.moveTo(cx - h * 0.45f, cy - h * 0.8f);
                path.lineTo(cx + h * 0.45f, cy - h * 0.8f);
                path.lineTo(cx + h * 0.3f, cy - h * 0.1f);
                path.lineTo(cx + h * 0.65f, cy + h * 0.2f);
                path.lineTo(cx - h * 0.65f, cy + h * 0.2f);
                path.lineTo(cx - h * 0.3f, cy - h * 0.1f);
                path.close();
                c.drawPath(path, p);
                c.drawLine(cx, cy + h * 0.2f, cx, cy + h * 0.9f, p);
                break;
            }
            default:
                break;
        }
    }
}
