package kr.moa.keyboard;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.inputmethodservice.InputMethodService;
import android.media.AudioManager;
import android.os.Build;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.text.InputType;
import android.text.TextUtils;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputMethodManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;

import org.json.JSONArray;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** 모아 키보드 입력기 서비스 */
public final class MoaKeyboardService extends InputMethodService
        implements KeyboardView.Listener, ToolbarView.Listener, Panels.Host {

    private static final int MAX_CLIPS = 30;
    private static final int MAX_RECENT = 40;

    private SharedPreferences prefs;
    private final HangulComposer hangul = new HangulComposer();
    private final Cheonjiin cheonjiin = new Cheonjiin(hangul);
    private String koLayout = Layouts.KO_QWERTY;
    private int punctIdx = -1;      // 천지인 .,?! 키를 거듭 누른 횟수

    // 단어 추천 · 오타 자동 수정
    private final Dictionary dict = new Dictionary();
    private volatile boolean dictReady;
    private final java.util.concurrent.ExecutorService worker =
            java.util.concurrent.Executors.newSingleThreadExecutor();
    private final android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
    private int suggestSeq;
    private String[] shownWords;
    private boolean suggestOn, autocorrectOn, fieldSuggest;
    private String acOriginal, acReplacement;   // 바로 전 자동 수정 (지우기 한 번이면 되돌림)
    private int learnedSinceSave;
    private static final long CLIP_CHIP_MS = 3 * 60 * 1000L;
    private String recentClip;          // 방금 복사한 글 (도구 막대 버튼으로 보여 줌)
    private long recentClipTime;
    private boolean passwordField;
    private long learnedResetSeen;

    private LinearLayout root;
    private ToolbarView toolbar;
    private FrameLayout content;
    private KeyboardView keyboard;
    private View panel;
    private int panelIcon;

    private KbTheme theme = KbTheme.LIGHT;
    private boolean korean = true;
    private boolean symbols;
    private int symPage;
    private int shift;              // 0 꺼짐, 1 한 번, 2 고정
    private boolean autoShifted;    // 자동 대문자로 켜진 쉬프트
    private int insetLeft, insetRight, insetBottom;   // 창 인셋으로 받은 바 크기
    private int overlapBottom, overlapLeft, overlapRight; // 화면 위치로 잰 겹침
    private int extraBottomDp;                         // 설정: 아래 여백 더하기
    private boolean numberRow = true;
    private boolean koOnEnglish = true;
    private boolean split;
    private boolean longDouble = true;
    private boolean shiftChorded;   // ⇧ 를 누른 채 친 글자가 있음
    private int field = Layouts.FIELD_NORMAL;
    private String layoutKey = "";

    private boolean vibrate, sound, autoCap, doubleSpace;
    private Vibrator vibrator;
    private AudioManager audio;

    private ClipboardManager clipboard;
    private final ArrayList<String> clips = new ArrayList<>();
    private final ClipboardManager.OnPrimaryClipChangedListener clipListener = this::captureClip;

    // ───────────────────────── 수명 주기 ─────────────────────────

    @Override
    public void onCreate() {
        super.onCreate();
        prefs = Prefs.get(this);
        korean = prefs.getBoolean(Prefs.KOREAN, true);
        vibrator = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
        audio = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        loadClips();
        learnedResetSeen = prefs.getLong(Prefs.USER_WORDS_RESET, 0);
        worker.execute(this::loadDictionary);
        if (clipboard != null) clipboard.addPrimaryClipChangedListener(clipListener);
    }

    /** 사전 불러오기 (작업 스레드) */
    private void loadDictionary() {
        try {
            String[][] files = {{"dict_en.txt", "en"}, {"dict_ko_common.txt", "phrase"}, {"dict_ko.txt", "ko"}};
            for (String[] f : files) {
                try (java.io.InputStreamReader r = new java.io.InputStreamReader(getAssets().open(f[0]),
                        java.nio.charset.StandardCharsets.UTF_8)) {
                    dict.load(r, !f[1].equals("en"), f[1].equals("phrase"));
                }
            }
            org.json.JSONObject o = new org.json.JSONObject(prefs.getString(Prefs.USER_WORDS, "{}"));
            java.util.Iterator<String> it = o.keys();
            while (it.hasNext()) {
                String w = it.next();
                dict.setLearned(w, o.optInt(w));
            }
        } catch (Exception ignored) {
            // 사전이 없어도 키보드는 동작한다
        }
        dictReady = true;
    }

    private void saveLearned() {
        if (learnedSinceSave == 0) return;
        learnedSinceSave = 0;
        prefs.edit().putString(Prefs.USER_WORDS, new org.json.JSONObject(dict.learnedWords()).toString()).apply();
    }

    private void learn(String word, int amount) {
        dict.learn(word, amount);
        if (++learnedSinceSave >= 10) saveLearned();
    }

    @Override
    public void onDestroy() {
        saveLearned();
        worker.shutdown();
        if (clipboard != null) clipboard.removePrimaryClipChangedListener(clipListener);
        super.onDestroy();
    }

    @Override
    public View onCreateInputView() {
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        toolbar = new ToolbarView(this);
        toolbar.setListener(this);
        content = new FrameLayout(this);
        keyboard = new KeyboardView(this);
        keyboard.setListener(this);
        content.addView(keyboard, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(toolbar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(content, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        // Android 15 부터 키보드 창이 내비게이션 바(작업 표시줄) 밑까지 그려진다.
        // 그 높이만큼 아래 여백을 두어 자판이 가리지 않게 한다(바탕색은 바 뒤까지 칠해짐).
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                android.graphics.Insets nav = insets.getInsets(WindowInsets.Type.navigationBars()
                        | WindowInsets.Type.tappableElement() | WindowInsets.Type.displayCutout());
                insetLeft = nav.left;
                insetRight = nav.right;
                insetBottom = nav.bottom;
                applyBottomPadding();
            }
            return insets;
        });
        // 기기에 따라 인셋이 전달되지 않는 경우가 있어, 그려진 위치를 직접 재서 바와 겹치는 만큼도 띄운다
        root.getViewTreeObserver().addOnGlobalLayoutListener(this::measureNavOverlap);
        panel = null;
        panelIcon = 0;
        layoutKey = "";
        return root;
    }

    @Override
    public boolean onEvaluateFullscreenMode() {
        return false; // 가로 화면에서도 앱 화면을 그대로 보이게
    }

    @Override
    public void onStartInputView(EditorInfo info, boolean restarting) {
        super.onStartInputView(info, restarting);
        loadSettings();
        cheonjiin.reset();
        punctIdx = -1;

        int cls = info.inputType & InputType.TYPE_MASK_CLASS;
        int var = info.inputType & InputType.TYPE_MASK_VARIATION;
        boolean password = cls == InputType.TYPE_CLASS_TEXT && (var == InputType.TYPE_TEXT_VARIATION_PASSWORD
                || var == InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
                || var == InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD);
        field = Layouts.FIELD_NORMAL;
        if (cls == InputType.TYPE_CLASS_TEXT) {
            if (var == InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
                    || var == InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS) field = Layouts.FIELD_EMAIL;
            else if (var == InputType.TYPE_TEXT_VARIATION_URI) field = Layouts.FIELD_URL;
        }
        symbols = cls == InputType.TYPE_CLASS_NUMBER || cls == InputType.TYPE_CLASS_PHONE
                || cls == InputType.TYPE_CLASS_DATETIME;
        symPage = 0;
        // 비밀번호·이메일·주소 칸은 영문으로 시작
        korean = !(password || field != Layouts.FIELD_NORMAL) && prefs.getBoolean(Prefs.KOREAN, true);
        fieldSuggest = cls == InputType.TYPE_CLASS_TEXT && !password && field == Layouts.FIELD_NORMAL
                && var != InputType.TYPE_TEXT_VARIATION_FILTER
                && (info.inputType & InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS) == 0;
        acReplacement = null;
        passwordField = password;
        updateClipChip();
        long reset = prefs.getLong(Prefs.USER_WORDS_RESET, 0);
        if (reset != learnedResetSeen) {      // 설정에서 '익힌 단어 지우기'를 누름
            learnedResetSeen = reset;
            dict.clearLearned();
            learnedSinceSave = 0;
        }
        shift = 0;
        autoShifted = false;

        showKeyboard();
        updateEnterKey(info);
        updateAutoShift();
        refresh(true);
        updateSuggestions();
    }

    @Override
    public void onFinishInputView(boolean finishingInput) {
        commitComposing();
        saveLearned();
        saveTouchBias();
        if (toolbar != null) toolbar.setSuggestions(null, false);
        super.onFinishInputView(finishingInput);
    }

    @Override
    public void onFinishInput() {
        cheonjiin.reset();
        super.onFinishInput();
    }

    @Override
    public void onUpdateSelection(int oldSelStart, int oldSelEnd, int newSelStart, int newSelEnd,
                                  int candStart, int candEnd) {
        super.onUpdateSelection(oldSelStart, oldSelEnd, newSelStart, newSelEnd, candStart, candEnd);
        if (cheonjiin.isActive() && (candEnd < 0 || newSelStart != candEnd || newSelEnd != candEnd)) {
            // 사용자가 다른 곳을 눌러 커서를 옮김 → 조합 끝
            cheonjiin.reset();
            InputConnection ic = getCurrentInputConnection();
            if (ic != null) ic.finishComposingText();
        }
        if (!cheonjiin.isActive()) updateAutoShift();
        updateSuggestions();
    }

    private void loadSettings() {
        theme = Prefs.theme(this);
        koLayout = prefs.getString(Prefs.KO_LAYOUT, Layouts.KO_QWERTY);
        hangul.setDanmoeum(Layouts.KO_DANMOEUM.equals(koLayout));
        numberRow = prefs.getBoolean(Prefs.NUMBER_ROW, true);
        extraBottomDp = prefs.getInt(Prefs.EXTRA_BOTTOM, 0);
        applyBottomPadding();
        koOnEnglish = prefs.getBoolean(Prefs.KO_ON_EN, true);
        split = prefs.getBoolean(Prefs.SPLIT, false);
        longDouble = prefs.getBoolean(Prefs.LONG_DOUBLE, true);
        hangul.setDoubleConsonant(prefs.getBoolean(Prefs.DOUBLE_TAP, false));
        if (keyboard != null) {
            keyboard.setLongPressMs(prefs.getInt(Prefs.LONG_PRESS, 450));
            keyboard.setTouchBias(prefs.getFloat(Prefs.TOUCH_BX, 0f), prefs.getFloat(Prefs.TOUCH_BY, 0f),
                    prefs.getBoolean(Prefs.TOUCH_LEARN, true));
        }
        vibrate = prefs.getBoolean(Prefs.VIBRATE, true);
        sound = prefs.getBoolean(Prefs.SOUND, false);
        autoCap = prefs.getBoolean(Prefs.AUTO_CAP, true);
        doubleSpace = prefs.getBoolean(Prefs.DOUBLE_SPACE, true);
        suggestOn = prefs.getBoolean(Prefs.SUGGEST, true);
        autocorrectOn = prefs.getBoolean(Prefs.AUTOCORRECT, true);
        if (keyboard != null) {
            keyboard.setTheme(theme);
            keyboard.setRowHeight(Prefs.rowHeightDp(this) * getResources().getDisplayMetrics().density);
            toolbar.setTheme(theme);
            root.setBackgroundColor(theme.background);
        }
        Window w = getWindow() != null ? getWindow().getWindow() : null;
        if (w != null) {
            w.setNavigationBarColor(theme.background);
            View decor = w.getDecorView();
            int flags = decor.getSystemUiVisibility();
            flags = theme.dark ? flags & ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
                    : flags | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
            decor.setSystemUiVisibility(flags);
        }
    }

    // ───────────────────────── 내비게이션 바 피하기 ─────────────────────────

    /** 키보드 창이 화면의 내비게이션 바·작업 표시줄과 얼마나 겹치는지 재어 둔다 */
    private void measureNavOverlap() {
        if (root == null || Build.VERSION.SDK_INT < Build.VERSION_CODES.R || !root.isAttachedToWindow()) return;
        android.view.WindowManager wm = getSystemService(android.view.WindowManager.class);
        if (wm == null) return;
        android.view.WindowMetrics m = wm.getCurrentWindowMetrics();
        android.graphics.Insets bars = m.getWindowInsets().getInsets(WindowInsets.Type.navigationBars()
                | WindowInsets.Type.tappableElement());
        android.graphics.Rect screen = m.getBounds();
        int[] loc = new int[2];
        root.getLocationOnScreen(loc);
        int bottom = loc[1] + root.getHeight();
        int right = loc[0] + root.getWidth();
        int ob = bars.bottom > 0 ? Math.max(0, bottom - (screen.bottom - bars.bottom)) : 0;
        int ol = bars.left > 0 ? Math.max(0, (screen.left + bars.left) - loc[0]) : 0;
        int or = bars.right > 0 ? Math.max(0, right - (screen.right - bars.right)) : 0;
        if (ob != overlapBottom || ol != overlapLeft || or != overlapRight) {
            overlapBottom = ob;
            overlapLeft = ol;
            overlapRight = or;
            applyBottomPadding();
        }
    }

    private void applyBottomPadding() {
        if (root == null) return;
        int extra = (int) (extraBottomDp * getResources().getDisplayMetrics().density);
        int l = Math.max(insetLeft, overlapLeft);
        int r = Math.max(insetRight, overlapRight);
        int b = Math.max(insetBottom, overlapBottom) + extra;
        if (root.getPaddingLeft() != l || root.getPaddingRight() != r || root.getPaddingBottom() != b) {
            root.setPadding(l, 0, r, b);
        }
    }

    // ───────────────────────── 자판 상태 ─────────────────────────

    private void refresh(boolean force) {
        if (keyboard == null) return;
        String key = korean + "|" + koLayout + "|" + (shift > 0) + "|" + symbols + "|" + symPage + "|" + numberRow + "|" + field + "|" + koOnEnglish + "|" + split + "|" + longDouble;
        if (force || !key.equals(layoutKey)) {
            layoutKey = key;
            java.util.List<java.util.List<Key>> rows = Layouts.build(korean, koLayout, shift > 0, symbols,
                    symPage, numberRow, field, koOnEnglish, longDouble);
            boolean cji = korean && !symbols && Layouts.KO_CHEONJIIN.equals(koLayout);
            keyboard.setRows(split && !cji ? Layouts.split(rows) : rows);
        }
        keyboard.setShiftState(shift);
        keyboard.setSpaceLabel(symbols ? "" : (korean ? "한국어" : "English"));
    }

    private void updateEnterKey(EditorInfo info) {
        if (keyboard == null || info == null) return;
        int action = info.imeOptions & EditorInfo.IME_MASK_ACTION;
        if (!useEditorAction(info)) {
            keyboard.setEnter(null, Icons.ENTER);
            return;
        }
        switch (action) {
            case EditorInfo.IME_ACTION_SEARCH:
                keyboard.setEnter(null, Icons.SEARCH);
                break;
            case EditorInfo.IME_ACTION_GO:
                keyboard.setEnter("이동", 0);
                break;
            case EditorInfo.IME_ACTION_SEND:
                keyboard.setEnter("전송", 0);
                break;
            case EditorInfo.IME_ACTION_NEXT:
                keyboard.setEnter("다음", 0);
                break;
            case EditorInfo.IME_ACTION_PREVIOUS:
                keyboard.setEnter("이전", 0);
                break;
            case EditorInfo.IME_ACTION_DONE:
                keyboard.setEnter("완료", 0);
                break;
            default:
                keyboard.setEnter(null, Icons.ENTER);
                break;
        }
    }

    private static boolean useEditorAction(EditorInfo info) {
        int action = info.imeOptions & EditorInfo.IME_MASK_ACTION;
        boolean multiLine = (info.inputType & InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0;
        boolean noAction = (info.imeOptions & EditorInfo.IME_FLAG_NO_ENTER_ACTION) != 0;
        return !multiLine && !noAction && action != EditorInfo.IME_ACTION_NONE
                && action != EditorInfo.IME_ACTION_UNSPECIFIED;
    }

    private void updateAutoShift() {
        if (korean || symbols || !autoCap || shift == 2) return;
        InputConnection ic = getCurrentInputConnection();
        EditorInfo ei = getCurrentInputEditorInfo();
        if (ic == null || ei == null) return;
        boolean want = ic.getCursorCapsMode(ei.inputType) != 0;
        if (want && shift == 0) {
            shift = 1;
            autoShifted = true;
            refresh(false);
        } else if (!want && shift == 1 && autoShifted) {
            shift = 0;
            autoShifted = false;
            refresh(false);
        }
    }

    // ───────────────────────── 키 처리 ─────────────────────────

    @Override
    public void onKey(Key k) {
        if (k.code != Key.PUNCT) punctIdx = -1;
        if (k.code != Key.DELETE) acReplacement = null;
        switch (k.code) {
            case Key.CJI:
                typeCheonjiin(k.text.charAt(0));
                break;
            case Key.PUNCT:
                typePunct();
                break;
            case Key.TEXT:
                typeText(k.text);
                break;
            case Key.SPACE:
                typeSpace();
                break;
            case Key.DELETE:
                deleteBackward();
                break;
            case Key.ENTER:
                typeEnter();
                break;
            case Key.SHIFT:
                if (shift == 1 && autoShifted) shift = 0;
                else shift = (shift + 1) % 3;
                autoShifted = false;
                refresh(false);
                break;
            case Key.SYMBOL:
                commitComposing();
                symbols = !symbols;
                symPage = 0;
                shift = 0;
                updateAutoShift();
                refresh(false);
                break;
            case Key.PAGE:
                symPage ^= 1;
                refresh(false);
                break;
            case Key.LANG:
                commitComposing();
                korean = !korean;
                prefs.edit().putBoolean(Prefs.KOREAN, korean).apply();
                symbols = false;
                shift = 0;
                autoShifted = false;
                updateAutoShift();
                refresh(false);
                break;
            case Key.EMOJI:
                showPanel(Icons.EMOJI);
                break;
            case Key.LEFT:
                commitComposing();
                sendDownUpKeyEvents(KeyEvent.KEYCODE_DPAD_LEFT);
                break;
            case Key.RIGHT:
                commitComposing();
                sendDownUpKeyEvents(KeyEvent.KEYCODE_DPAD_RIGHT);
                break;
            default:
                break;
        }
    }

    private void typeText(String s) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null || s == null) return;
        if (korean && !symbols && s.length() == 1 && HangulComposer.isJamo(s.charAt(0))) {
            String done = hangul.input(s.charAt(0));
            ic.beginBatchEdit();
            if (!done.isEmpty()) ic.commitText(done, 1);
            ic.setComposingText(hangul.composing(), 1);
            ic.endBatchEdit();
        } else {
            if (s.length() == 1 && ".,?!".indexOf(s.charAt(0)) >= 0) wordBoundary(true);
            commitComposing();
            ic.commitText(s, 1);
        }
        if (shift == 1 && keyboard != null && keyboard.isShiftHeld()) {
            shiftChorded = true;   // ⇧ 를 누른 채 치는 중: 뗄 때까지 유지
        } else if (shift == 1) {
            shift = 0;
            autoShifted = false;
            refresh(false);
        }
        updateAutoShift();
    }

    @Override
    public void onShiftReleased() {
        if (shiftChorded) {
            shiftChorded = false;
            if (shift == 1) {
                shift = 0;
                autoShifted = false;
                refresh(false);
            }
        }
    }

    private boolean cheonjiinMode() {
        return korean && !symbols && Layouts.KO_CHEONJIIN.equals(koLayout);
    }

    private void typeCheonjiin(char key) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        String out = cheonjiin.press(key);
        ic.beginBatchEdit();
        if (!out.isEmpty()) ic.commitText(out, 1);
        ic.setComposingText(cheonjiin.composing(), 1);
        ic.endBatchEdit();
    }

    /** 천지인 .,?! 키: 거듭 누르면 . → , → ? → ! */
    private void typePunct() {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        if (punctIdx < 0) wordBoundary(true);
        commitComposing();
        String p = ".,?!";
        if (punctIdx >= 0) {
            punctIdx = (punctIdx + 1) % p.length();
            ic.beginBatchEdit();
            ic.deleteSurroundingText(1, 0);
            ic.commitText(String.valueOf(p.charAt(punctIdx)), 1);
            ic.endBatchEdit();
        } else {
            punctIdx = 0;
            ic.commitText(".", 1);
        }
    }

    private void typeSpace() {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        // 천지인: 자음을 거듭 누르던 중이면 스페이스는 '끊기'만 한다 (예: ㄴ, 스페이스, ㄴ → ㄴㄴ)
        if (cheonjiinMode() && cheonjiin.breakCycle()) return;
        boolean fixed = wordBoundary(true);
        commitComposing();
        if (doubleSpace && !symbols && !fixed) {
            CharSequence before = ic.getTextBeforeCursor(2, 0);
            if (before != null && before.length() == 2 && before.charAt(1) == ' '
                    && Character.isLetterOrDigit(before.charAt(0))) {
                ic.beginBatchEdit();
                ic.deleteSurroundingText(1, 0);
                ic.commitText(". ", 1);
                ic.endBatchEdit();
                updateAutoShift();
                return;
            }
        }
        ic.commitText(" ", 1);
        if (fixed) {
            acReplacement = acReplacementPending;   // 바로 지우면 되돌릴 수 있게
        }
        updateAutoShift();
    }

    private void typeEnter() {
        InputConnection ic = getCurrentInputConnection();
        EditorInfo ei = getCurrentInputEditorInfo();
        if (ic == null) return;
        wordBoundary(false);
        commitComposing();
        if (ei != null && useEditorAction(ei)) {
            ic.performEditorAction(ei.imeOptions & EditorInfo.IME_MASK_ACTION);
        } else {
            sendDownUpKeyEvents(KeyEvent.KEYCODE_ENTER);
        }
        updateAutoShift();
    }

    @Override
    public void deleteBackward() {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        if (acReplacement != null && undoAutocorrect(ic)) return;
        if (cheonjiinMode()) {
            String out = cheonjiin.backspace();
            if (out != null) {
                ic.beginBatchEdit();
                if (!out.isEmpty()) ic.commitText(out, 1);
                ic.setComposingText(cheonjiin.composing(), 1);
                ic.endBatchEdit();
                return;
            }
        } else if (hangul.backspace()) {
            String comp = hangul.composing();
            if (comp.isEmpty()) {
                ic.commitText("", 1);
            } else {
                ic.setComposingText(comp, 1);
            }
            return;
        }
        CharSequence sel = ic.getSelectedText(0);
        if (!TextUtils.isEmpty(sel)) {
            ic.commitText("", 1);
        } else {
            sendDownUpKeyEvents(KeyEvent.KEYCODE_DEL);
        }
        updateAutoShift();
    }

    private void commitComposing() {
        if (!cheonjiin.isActive()) return;
        String text = cheonjiin.finish(); // 천지인의 ㆍ 처럼 글자가 안 된 것은 버린다
        InputConnection ic = getCurrentInputConnection();
        if (ic != null) ic.commitText(text, 1);
    }

    @Override
    public boolean onLongPress(Key k) {
        if (k.code == Key.LANG || k.code == Key.SPACE) {
            InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
            if (imm != null) imm.showInputMethodPicker();
            return true;
        }
        if (k.hint != null) {
            if (korean && !symbols && k.hint.length() == 1 && HangulComposer.isJamo(k.hint.charAt(0))) {
                typeText(k.hint);   // ㄲ 등은 조합기로 넣어야 글자가 이어진다(까, 낚)
                return true;
            }
            commitComposing();
            InputConnection ic = getCurrentInputConnection();
            if (ic != null) ic.commitText(k.hint, 1);
            if (shift == 1) {
                shift = 0;
                autoShifted = false;
                refresh(false);
            }
            return true;
        }
        return false;
    }

    @Override
    public void onSpaceSwipe(int steps) {
        commitComposing();
        int code = steps > 0 ? KeyEvent.KEYCODE_DPAD_RIGHT : KeyEvent.KEYCODE_DPAD_LEFT;
        for (int i = 0; i < Math.abs(steps); i++) sendDownUpKeyEvents(code);
    }

    @Override
    public void onPressFeedback(Key k) {
        if (vibrate && vibrator != null && vibrator.hasVibrator()) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                vibrator.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_TICK));
            } else {
                vibrator.vibrate(VibrationEffect.createOneShot(12, VibrationEffect.DEFAULT_AMPLITUDE));
            }
        }
        if (sound && audio != null) {
            int fx = k.code == Key.DELETE ? AudioManager.FX_KEYPRESS_DELETE
                    : k.code == Key.SPACE ? AudioManager.FX_KEYPRESS_SPACEBAR
                    : k.code == Key.ENTER ? AudioManager.FX_KEYPRESS_RETURN
                    : AudioManager.FX_KEYPRESS_STANDARD;
            audio.playSoundEffect(fx, -1);
        }
    }

    // ───────────────────────── 손버릇 보정 · 경계 판단 ─────────────────────────

    private void saveTouchBias() {
        if (keyboard == null || keyboard.takeBiasSamples() == 0) return;
        prefs.edit().putFloat(Prefs.TOUCH_BX, keyboard.getBiasX())
                .putFloat(Prefs.TOUCH_BY, keyboard.getBiasY()).apply();
    }

    /** 두 키 경계를 눌렀을 때: 지금 쓰는 단어에 이어 붙여 말이 되는 쪽을 고른다 */
    @Override
    public boolean preferAlt(Key primary, Key alt) {
        if (!dictReady || !fieldSuggest || symbols) return false;
        if (korean && !Layouts.KO_QWERTY.equals(koLayout)) return false;   // 단모음은 같은 키 두 번 규칙이 있어 제외
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return false;
        String w = currentWord(ic);
        if (w == null || w.isEmpty() || Dictionary.isKoreanWord(w) != korean) return false;
        String keys = Dictionary.keysOf(w, korean);
        if (keys.isEmpty()) return false;
        String pk = keys + Dictionary.keysOf(primary.text, korean);
        String ak = keys + Dictionary.keysOf(alt.text, korean);
        return !dict.hasPrefix(pk, korean) && dict.hasPrefix(ak, korean);
    }

    // ───────────────────────── 단어 추천 · 자동 수정 ─────────────────────────

    private String acReplacementPending;

    private static boolean isWordChar(char c) {
        return Character.isLetter(c) || c == '\'';
    }

    /** 커서 바로 앞의 단어. 단어 가운데에 커서가 있으면 null */
    private String currentWord(InputConnection ic) {
        CharSequence before = ic.getTextBeforeCursor(48, 0);
        if (before == null) return null;
        CharSequence after = ic.getTextAfterCursor(1, 0);
        if (after != null && after.length() > 0 && isWordChar(after.charAt(0))) return null;
        int i = before.length();
        while (i > 0 && isWordChar(before.charAt(i - 1))) i--;
        while (i < before.length() && before.charAt(i) == '\'') i++;
        return before.subSequence(i, before.length()).toString();
    }

    /**
     * 단어가 끝남(스페이스·문장부호·엔터). 사전에 없는 말이면 고치고, 아니면 익힌다.
     *
     * @return 자동 수정했으면 true
     */
    private boolean wordBoundary(boolean correct) {
        acReplacementPending = null;
        InputConnection ic = getCurrentInputConnection();
        if (ic == null || !fieldSuggest || symbols) return false;
        commitComposing();
        String w = currentWord(ic);
        if (w == null || w.isEmpty()) return false;
        if (correct && autocorrectOn && dictReady) {
            String fix = dict.autocorrect(w);
            if (fix != null) {
                ic.beginBatchEdit();
                ic.deleteSurroundingText(w.length(), 0);
                ic.commitText(fix, 1);
                ic.endBatchEdit();
                acOriginal = w;
                acReplacementPending = fix;
                return true;
            }
        }
        learn(w, 1);
        return false;
    }

    /** 자동 수정 바로 뒤에 지우기를 누르면 원래 쓴 말로 되돌린다 */
    private boolean undoAutocorrect(InputConnection ic) {
        String rep = acReplacement;
        acReplacement = null;
        CharSequence b = ic.getTextBeforeCursor(rep.length() + 1, 0);
        if (b == null || b.length() != rep.length() + 1 || !b.toString().startsWith(rep)) return false;
        ic.beginBatchEdit();
        ic.deleteSurroundingText(rep.length() + 1, 0);
        ic.commitText(acOriginal, 1);
        ic.endBatchEdit();
        learn(acOriginal, 2);          // 일부러 쓴 말 → 다음부터 고치지 않음
        return true;
    }

    /** 커서 앞 단어로 추천 줄을 새로 그린다(계산은 작업 스레드에서) */
    private void updateSuggestions() {
        if (toolbar == null) return;
        InputConnection ic = getCurrentInputConnection();
        String w = !suggestOn || !fieldSuggest || symbols || panelIcon != 0 || !dictReady || ic == null
                ? null : currentWord(ic);
        int seq = ++suggestSeq;
        if (w == null || w.isEmpty() || Dictionary.keysOf(w, Dictionary.isKoreanWord(w)).isEmpty()) {
            shownWords = null;
            toolbar.setSuggestions(null, false);
            return;
        }
        boolean ac = autocorrectOn;
        worker.execute(() -> {
            java.util.List<String> list = dict.suggest(w, 3);
            String fix = ac ? dict.autocorrect(w) : null;
            main.post(() -> {
                if (seq != suggestSeq) return;
                String best = fix != null ? fix : list.isEmpty() ? "" : list.get(0);
                String second = "";
                for (String x : list) {
                    if (!x.equals(best)) {
                        second = x;
                        break;
                    }
                }
                shownWords = new String[]{w, best, second};
                toolbar.setSuggestions(shownWords, fix != null);
            });
        });
    }

    /** 최근 복사한 글 버튼을 보이거나 숨긴다 */
    private void updateClipChip() {
        if (toolbar == null) return;
        boolean fresh = recentClip != null && SystemClock.uptimeMillis() - recentClipTime < CLIP_CHIP_MS;
        if (!fresh) recentClip = null;
        toolbar.setClipChip(fresh && !passwordField ? recentClip : null);
        if (fresh) {
            main.removeCallbacks(clipExpire);
            main.postDelayed(clipExpire, CLIP_CHIP_MS - (SystemClock.uptimeMillis() - recentClipTime) + 50);
        }
    }

    private final Runnable clipExpire = this::updateClipChip;

    @Override
    public void onClipChip() {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null || recentClip == null) return;
        commitComposing();
        ic.commitText(recentClip, 1);
        recentClip = null;          // 한 번 붙이면 버튼은 사라진다(클립보드 패널에는 남음)
        updateClipChip();
    }

    @Override
    public void onSuggestion(int index) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null || shownWords == null) return;
        String word = shownWords[index];
        if (word.isEmpty()) return;
        cheonjiin.reset();
        ic.finishComposingText();
        String cur = currentWord(ic);
        ic.beginBatchEdit();
        if (cur != null && !cur.isEmpty()) ic.deleteSurroundingText(cur.length(), 0);
        ic.commitText(word + " ", 1);
        ic.endBatchEdit();
        acReplacement = null;
        learn(word, index == 0 ? 2 : 1);   // 입력한 그대로를 고르면 '아는 말'로
        if (shift == 1) {
            shift = 0;
            autoShifted = false;
            refresh(false);
        }
    }

    // ───────────────────────── 도구 막대 / 패널 ─────────────────────────

    @Override
    public void onToolbar(int icon) {
        switch (icon) {
            case Icons.SETTINGS: {
                commitComposing();
                android.content.Intent i = new android.content.Intent(this, SettingsActivity.class);
                i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
                break;
            }
            case Icons.HIDE:
                commitComposing();
                requestHideSelf(0);
                break;
            default:
                showPanel(icon);
                break;
        }
    }

    private void showPanel(int icon) {
        if (panelIcon == icon) {
            showKeyboard();
            return;
        }
        toolbar.setSuggestions(null, false);
        commitComposing();
        if (icon == Icons.CLIPBOARD) captureClip();
        int h = keyboard.getHeight() > 0 ? keyboard.getHeight() : keyboard.getMeasuredHeight();
        View v;
        if (icon == Icons.EMOJI) v = Panels.emoji(this, theme, h, korean ? "가" : "ABC", this);
        else if (icon == Icons.CLIPBOARD) v = Panels.clipboard(this, theme, h, this);
        else if (icon == Icons.EDIT) v = Panels.editor(this, theme, h, this);
        else return;
        if (panel != null) content.removeView(panel);
        panel = v;
        panelIcon = icon;
        content.addView(panel, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, h));
        keyboard.setVisibility(View.INVISIBLE); // 높이는 그대로 유지
        toolbar.setActive(icon);
    }

    private void showKeyboard() {
        if (content == null) return;
        if (panel != null) content.removeView(panel);
        panel = null;
        panelIcon = 0;
        keyboard.setVisibility(View.VISIBLE);
        toolbar.setActive(0);
    }

    @Override
    public void commitText(String s) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        commitComposing();
        ic.commitText(s, 1);
        if (panelIcon == Icons.EMOJI && !" ".equals(s)) addRecentEmoji(s);
    }

    @Override
    public void backToKeyboard() {
        showKeyboard();
    }

    @Override
    public void contextAction(int id) {
        commitComposing();
        InputConnection ic = getCurrentInputConnection();
        if (ic != null) ic.performContextMenuAction(id);
    }

    @Override
    public void moveCursor(int keyCode, boolean select) {
        commitComposing();
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        if (!select) {
            sendDownUpKeyEvents(keyCode);
            return;
        }
        long now = SystemClock.uptimeMillis();
        int meta = KeyEvent.META_SHIFT_ON | KeyEvent.META_SHIFT_LEFT_ON;
        ic.sendKeyEvent(new KeyEvent(now, now, KeyEvent.ACTION_DOWN, keyCode, 0, meta));
        ic.sendKeyEvent(new KeyEvent(now, now, KeyEvent.ACTION_UP, keyCode, 0, meta));
    }

    // ───────────────────────── 최근 이모지 ─────────────────────────

    @Override
    public List<String> recentEmoji() {
        String s = prefs.getString(Prefs.RECENT_EMOJI, "");
        if (s.isEmpty()) return new ArrayList<>();
        return new ArrayList<>(Arrays.asList(s.split(" ")));
    }

    private void addRecentEmoji(String e) {
        List<String> list = recentEmoji();
        list.remove(e);
        list.add(0, e);
        while (list.size() > MAX_RECENT) list.remove(list.size() - 1);
        prefs.edit().putString(Prefs.RECENT_EMOJI, TextUtils.join(" ", list)).apply();
    }

    // ───────────────────────── 클립보드 ─────────────────────────

    private void captureClip() {
        try {
            if (clipboard == null || !clipboard.hasPrimaryClip()) return;
            ClipData clip = clipboard.getPrimaryClip();
            if (clip == null || clip.getItemCount() == 0) return;
            CharSequence t = clip.getItemAt(0).coerceToText(this);
            if (TextUtils.isEmpty(t)) return;
            String s = t.toString();
            if (s.trim().isEmpty()) return;
            boolean isNew = clips.isEmpty() || !clips.get(0).equals(s);
            if (isNew) {
                // 민감한 내용(비밀번호 등)으로 표시된 복사는 버튼으로 보여 주지 않는다
                android.os.PersistableBundle ex = clip.getDescription().getExtras();
                boolean sensitive = ex != null && ex.getBoolean("android.content.extra.IS_SENSITIVE", false);
                recentClip = sensitive ? null : s;
                recentClipTime = SystemClock.uptimeMillis();
                updateClipChip();
            }
            clips.remove(s);
            clips.add(0, s);
            while (clips.size() > MAX_CLIPS) clips.remove(clips.size() - 1);
            saveClips();
        } catch (SecurityException ignored) {
            // 기본 키보드가 아닐 때 등 클립보드를 읽을 수 없는 경우
        }
    }

    private void loadClips() {
        clips.clear();
        try {
            JSONArray a = new JSONArray(prefs.getString(Prefs.CLIPS, "[]"));
            for (int i = 0; i < a.length(); i++) clips.add(a.getString(i));
        } catch (Exception ignored) {
            // 저장 값이 깨졌으면 비운다
        }
    }

    private void saveClips() {
        prefs.edit().putString(Prefs.CLIPS, new JSONArray(clips).toString()).apply();
    }

    @Override
    public List<String> clips() {
        return clips;
    }

    @Override
    public void removeClip(String s) {
        clips.remove(s);
        saveClips();
    }

    @Override
    public void clearClips() {
        clips.clear();
        saveClips();
    }
}
