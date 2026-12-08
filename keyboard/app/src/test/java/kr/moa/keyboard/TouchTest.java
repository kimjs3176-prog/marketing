package kr.moa.keyboard;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.List;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, qualifiers = "w1280dp-h800dp-land-mdpi")
public class TouchTest {

    private final List<String> typed = new ArrayList<>();
    private boolean preferAlt;
    private final List<Integer> swipes = new ArrayList<>();

    private KeyboardView view() {
        KeyboardView kv = new KeyboardView(RuntimeEnvironment.getApplication());
        kv.setRowHeight(52);
        kv.setRows(Layouts.build(false, Layouts.KO_QWERTY, false, false, 0, false, Layouts.FIELD_NORMAL));
        kv.setListener(new KeyboardView.Listener() {
            public void onKey(Key k) { typed.add(k.text); }
            public boolean onLongPress(Key k) { return false; }
            public void onSpaceSwipe(int s) { }
            public void onPressFeedback(Key k) { }
            public boolean preferAlt(Key p, Key a) { return preferAlt; }
            public void onShiftReleased() { }
            public void onDeleteSwipe(int w) { swipes.add(w); }
            public void onDeleteSwipeEnd() { swipes.add(-1); }
        });
        kv.measure(View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
        kv.layout(0, 0, 1280, kv.getMeasuredHeight());
        try {
            java.lang.reflect.Method m = KeyboardView.class.getDeclaredMethod("layoutKeys");
            m.setAccessible(true);
            m.invoke(kv);
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
        return kv;
    }

    private static void send(View v, int action, float x, float y) {
        long t = SystemClock.uptimeMillis();
        MotionEvent e = MotionEvent.obtain(t, t, action, x, y, 0);
        v.onTouchEvent(e);
        e.recycle();
    }

    private static float[] center(KeyboardView kv, String label) throws Exception {
        java.lang.reflect.Field f = KeyboardView.class.getDeclaredField("rows");
        f.setAccessible(true);
        @SuppressWarnings("unchecked") List<List<Key>> rows = (List<List<Key>>) f.get(kv);
        for (List<Key> r : rows) for (Key k : r) {
            if (label.equals(k.label)) return new float[]{k.x + k.w / 2, k.y + k.h / 2, k.w, k.h};
        }
        throw new AssertionError(label);
    }

    @Test
    public void slidingFingerKeepsFirstKey() throws Exception {
        KeyboardView kv = view();
        float[] e = center(kv, "e");
        send(kv, MotionEvent.ACTION_DOWN, e[0], e[1]);
        send(kv, MotionEvent.ACTION_MOVE, e[0] + e[2] * 0.9f, e[1]);   // 옆(r)으로 굴러감
        send(kv, MotionEvent.ACTION_UP, e[0] + e[2] * 0.9f, e[1]);
        assertEquals("[e]", typed.toString());
    }

    @Test
    public void boundaryTapAsksForBetterWord() throws Exception {
        KeyboardView kv = view();
        float[] w = center(kv, "w");
        float edge = w[0] + w[2] * 0.48f;                            // w 와 e 경계
        preferAlt = true;
        send(kv, MotionEvent.ACTION_DOWN, edge, w[1]);
        send(kv, MotionEvent.ACTION_UP, edge, w[1]);
        preferAlt = false;
        float[] c = center(kv, "w");
        send(kv, MotionEvent.ACTION_DOWN, c[0], c[1]);                // 가운데는 묻지 않음
        send(kv, MotionEvent.ACTION_UP, c[0], c[1]);
        assertEquals("[e, w]", typed.toString());
    }

    @Test
    public void learnsLowTappingHabit() throws Exception {
        KeyboardView kv = view();
        float[] a = center(kv, "a");
        for (int i = 0; i < 150; i++) {                                // 늘 키의 아래쪽을 누름
            send(kv, MotionEvent.ACTION_DOWN, a[0], a[1] + a[3] * 0.3f);
            send(kv, MotionEvent.ACTION_UP, a[0], a[1] + a[3] * 0.3f);
        }
        assertTrue("biasY=" + kv.getBiasY(), kv.getBiasY() > 0.2f);
        // 이제 a 줄 바로 아래 경계(z 줄 위쪽)를 눌러도 a 로 본다
        typed.clear();
        float y = a[1] + a[3] * 0.6f;
        send(kv, MotionEvent.ACTION_DOWN, a[0], y);
        send(kv, MotionEvent.ACTION_UP, a[0], y);
        assertEquals("[a]", typed.toString());
    }

    private static float[] keyCenter(KeyboardView kv, int code) throws Exception {
        java.lang.reflect.Field f = KeyboardView.class.getDeclaredField("rows");
        f.setAccessible(true);
        @SuppressWarnings("unchecked") List<List<Key>> rows = (List<List<Key>>) f.get(kv);
        for (List<Key> r : rows) for (Key k : r) {
            if (k.code == code) return new float[]{k.x + k.w / 2, k.y + k.h / 2, k.w, k.h};
        }
        throw new AssertionError(code);
    }

    @Test
    public void deleteTapDeletesOnceOnRelease() throws Exception {
        KeyboardView kv = view();
        float[] d = keyCenter(kv, Key.DELETE);
        send(kv, MotionEvent.ACTION_DOWN, d[0], d[1]);
        assertEquals(0, typed.size());          // 누르는 순간에는 아직
        send(kv, MotionEvent.ACTION_UP, d[0], d[1]);
        assertEquals(1, typed.size());
        assertTrue(swipes.isEmpty());
    }

    @Test
    public void deleteSwipeSelectsWords() throws Exception {
        KeyboardView kv = view();
        float[] d = keyCenter(kv, Key.DELETE);
        send(kv, MotionEvent.ACTION_DOWN, d[0], d[1]);
        send(kv, MotionEvent.ACTION_MOVE, d[0] - 30, d[1]);
        send(kv, MotionEvent.ACTION_MOVE, d[0] - 250, d[1]);
        send(kv, MotionEvent.ACTION_MOVE, d[0] - 5, d[1]);      // 되돌아오면 0
        send(kv, MotionEvent.ACTION_MOVE, d[0] - 40, d[1]);
        send(kv, MotionEvent.ACTION_UP, d[0] - 40, d[1]);
        assertEquals(0, typed.size());          // 한 글자 지우기는 일어나지 않음
        assertEquals(1, (int) swipes.get(0));
        assertTrue(swipes.get(1) > 1);
        assertTrue(swipes.contains(0));
        assertEquals(-1, (int) swipes.get(swipes.size() - 1));
    }
}
