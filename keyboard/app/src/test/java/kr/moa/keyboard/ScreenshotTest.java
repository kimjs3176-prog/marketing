package kr.moa.keyboard;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;

import org.robolectric.RuntimeEnvironment;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.io.File;
import java.io.FileOutputStream;

/** 자판 모양을 PNG 로 그려 build/screenshots 에 남긴다(눈으로 확인용) */
@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 34, qualifiers = "w1280dp-h800dp-land-mdpi")
public class ScreenshotTest {

    private void shot(String name, KbTheme theme, boolean korean, boolean shifted, boolean symbols,
                      int shiftState, String enter) throws Exception {
        shot(name, theme, korean, Layouts.KO_QWERTY, shifted, symbols, shiftState, enter);
    }

    private java.util.function.Consumer<ToolbarView> toolbarSetup = t -> { };
    private boolean splitShot;
    private java.util.List<java.util.List<Key>> rowsOverride;

    private void shot(String name, KbTheme theme, boolean korean, String ko, boolean shifted, boolean symbols,
                      int shiftState, String enter) throws Exception {
        Context c = RuntimeEnvironment.getApplication();
        int width = 1280;
        ToolbarView tb = new ToolbarView(c);
        tb.setTheme(theme);
        toolbarSetup.accept(tb);
        KeyboardView kv = new KeyboardView(c);
        kv.setTheme(theme);
        kv.setRowHeight(52);
        java.util.List<java.util.List<Key>> rows = Layouts.build(korean, ko, shifted, symbols, 0, true,
                Layouts.FIELD_NORMAL);
        if (rowsOverride != null) {
            rows = rowsOverride;
            kv.setRowHeight(65);
        }
        kv.setRows(splitShot ? Layouts.split(rows) : rows);
        kv.setShiftState(shiftState);
        kv.setSpaceLabel(symbols || rowsOverride != null ? "" : korean ? "한국어" : "English");
        kv.setEnter(enter, Icons.ENTER);
        int ws = View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY);
        int hs = View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED);
        tb.measure(ws, hs);
        kv.measure(ws, hs);
        tb.layout(0, 0, width, tb.getMeasuredHeight());
        kv.layout(0, 0, width, kv.getMeasuredHeight());
        Bitmap b = Bitmap.createBitmap(width, tb.getMeasuredHeight() + kv.getMeasuredHeight(), Bitmap.Config.ARGB_8888);
        Canvas cv = new Canvas(b);
        cv.save();
        cv.clipRect(0, 0, width, tb.getMeasuredHeight());
        tb.draw(cv);
        cv.restore();
        cv.translate(0, tb.getMeasuredHeight());
        cv.clipRect(0, 0, width, kv.getMeasuredHeight());
        kv.draw(cv);
        File dir = new File("build/screenshots");
        dir.mkdirs();
        try (FileOutputStream out = new FileOutputStream(new File(dir, name + ".png"))) {
            b.compress(Bitmap.CompressFormat.PNG, 100, out);
        }
    }

    @Test
    public void render() throws Exception {
        shot("ko-light", KbTheme.LIGHT, true, false, false, 0, null);
        shot("ko-shift-dark", KbTheme.DARK, true, true, false, 1, "완료");
        shot("en-light", KbTheme.LIGHT, false, false, false, 0, null);
        shot("sym-dark", KbTheme.DARK, true, false, true, 0, null);
        toolbarSetup = t -> t.setSuggestions(new String[]{"안녕하세오", "안녕하세요", "안녕히"}, true);
        shot("suggest-light", KbTheme.LIGHT, true, false, false, 0, null);
        toolbarSetup = t -> t.setClipChip("서울특별시 서초구 강남대로 123, 4층 회의실");
        shot("clipchip-dark", KbTheme.DARK, true, false, false, 0, null);
        toolbarSetup = t -> { };
        splitShot = true;
        shot("split-light", KbTheme.LIGHT, true, false, false, 0, null);
        splitShot = false;
        rowsOverride = Layouts.numpad(Layouts.PAD_PHONE);
        shot("numpad-light", KbTheme.LIGHT, true, false, false, 0, null);
        rowsOverride = null;
        toolbarSetup = t -> t.setStatus("한국어  ·  한/영 키 또는 Shift+Space 로 바꾸기");
        shot("hwbar-dark", KbTheme.DARK, true, false, false, 0, null);
        toolbarSetup = t -> t.setSuggestions(new String[]{"ㅇㄴ", "안녕하세요. 좋은 하루 되세요!", ""}, true);
        shot("shortcut-light", KbTheme.LIGHT, true, false, false, 0, null);
        toolbarSetup = t -> { };
        splitShot = false;
        shot("danmoeum-light", KbTheme.LIGHT, true, Layouts.KO_DANMOEUM, false, false, 0, null);
        shot("cheonjiin-light", KbTheme.LIGHT, true, Layouts.KO_CHEONJIIN, false, false, 0, null);
        shot("cheonjiin-dark", KbTheme.DARK, true, Layouts.KO_CHEONJIIN, false, false, 0, "검색");
    }
}
