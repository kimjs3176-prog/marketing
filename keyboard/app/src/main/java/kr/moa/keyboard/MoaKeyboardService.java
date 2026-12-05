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
    private final ArrayList<String> pinned = new ArrayList<>();   // 📌 고정한 글 (지워지지 않음)

    // 상용구
    private Shortcuts shortcuts = new Shortcuts();
    private String shortcutToken;   // 추천 줄에 상용구를 보여 주는 중이면 그 줄임말

    // 숫자 패드
    private boolean numpadOn = true;
    private boolean numberField;    // 숫자·전화번호·날짜 칸
    private boolean numpad;         // 지금 숫자 패드를 보여 주는 중
    private int padKind = Layouts.PAD_NUMBER;

    // ⌫ 밀어서 지우기
    private int dsAnchor = -1;      // 밀기 시작할 때 커서 위치
    private int dsWords;

    // 떠 있는 자판
    private FrameLayout frame;      // 입력 창 전체 (떠 있을 때는 투명한 큰 판)
    private View handle;            // 떠 있는 자판을 옮기는 손잡이
    private boolean floating;
    private float floatX = 0.5f, floatY = 1f;

    // 외장 키보드
    private boolean hwMode;         // 외장 키보드가 연결되어 화면 자판 대신 막대만 보여 줌
    private boolean altRightAlone;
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
        loadPinned();
        learnedResetSeen = prefs.getLong(Prefs.USER_WORDS_RESET, 0);
        worker.execute(this::loadDictionary);
        hangul.setDoubleSplit(this::keepWholeDouble);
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
        handle = new HandleView(this);
        root.addView(handle, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                (int) (22 * getResources().getDisplayMetrics().density)));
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
        root.getViewTreeObserver().addOnGlobalLayoutListener(() -> {
            measureNavOverlap();
            placeFloating();
        });
        frame = new FrameLayout(this);
        frame.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, android.view.Gravity.BOTTOM));
        panel = null;
        panelIcon = 0;
        layoutKey = "";
        applyFloating();
        return frame;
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
        numberField = cls == InputType.TYPE_CLASS_NUMBER || cls == InputType.TYPE_CLASS_PHONE
                || cls == InputType.TYPE_CLASS_DATETIME;
        padKind = cls == InputType.TYPE_CLASS_PHONE ? Layouts.PAD_PHONE
                : cls == InputType.TYPE_CLASS_DATETIME ? Layouts.PAD_DATETIME : Layouts.PAD_NUMBER;
        numpad = numberField && numpadOn;
        symbols = numberField && !numpadOn;
        symPage = 0;
        dsAnchor = -1;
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
        updateHwMode();
        maybeCheckUpdate();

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
        shortcuts = Shortcuts.parse(prefs.getString(Prefs.SHORTCUTS, "{}"));
        numpadOn = prefs.getBoolean(Prefs.NUMPAD, true);
        boolean fl = prefs.getBoolean(Prefs.FLOATING, false);
        floatX = prefs.getFloat(Prefs.FLOAT_X, 0.5f);
        floatY = prefs.getFloat(Prefs.FLOAT_Y, 1f);
        if (fl != floating) {
            floating = fl;
            applyFloating();
        }
        if (keyboard != null) {
            keyboard.setDeleteSwipe(prefs.getBoolean(Prefs.DELETE_SWIPE, true));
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
            toolbar.setTheme(theme);
            toolbar.setFloating(floating);
            applyRootBackground();
            handle.invalidate();
        }
        Window w = getWindow() != null ? getWindow().getWindow() : null;
        if (w != null) {
            w.setNavigationBarColor(floating ? android.graphics.Color.TRANSPARENT : theme.background);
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
        if (floating) {   // 떠 있을 때는 바를 피해 위치를 잡으므로 여백이 필요 없다
            int pb = (int) (6 * getResources().getDisplayMetrics().density);
            if (root.getPaddingLeft() != 0 || root.getPaddingRight() != 0 || root.getPaddingBottom() != pb) {
                root.setPadding(0, 0, 0, pb);
            }
            return;
        }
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
        String key = korean + "|" + koLayout + "|" + (shift > 0) + "|" + symbols + "|" + symPage + "|" + numberRow
                + "|" + field + "|" + koOnEnglish + "|" + split + "|" + longDouble + "|" + numpad + "|" + padKind
                + "|" + floating;
        if (force || !key.equals(layoutKey)) {
            layoutKey = key;
            java.util.List<java.util.List<Key>> rows;
            if (numpad) {
                rows = Layouts.numpad(padKind);
            } else {
                rows = Layouts.build(korean, koLayout, shift > 0, symbols, symPage, numberRow, field,
                        koOnEnglish, longDouble);
                if (symbols && numberField) rows = withNumpadReturn(rows);
                boolean cji = korean && !symbols && Layouts.KO_CHEONJIIN.equals(koLayout);
                if (split && !cji && !floating) rows = Layouts.split(rows);
            }
            float row = Prefs.rowHeightDp(this) * getResources().getDisplayMetrics().density;
            if (floating) row *= 0.82f;
            if (numpad) row *= (numberRow ? 5f : 4f) / 4f;   // 글자 자판과 같은 높이로 큼직하게
            keyboard.setRowHeight(row);
            keyboard.setRows(rows);
        }
        keyboard.setShiftState(shift);
        keyboard.setSpaceLabel(numpad ? "␣" : symbols ? "" : (korean ? "한국어" : "English"));
    }

    /** 숫자 칸에서 기호 자판을 열었을 때: '가/ABC' 대신 '123' 으로 숫자 패드에 돌아간다 */
    private static java.util.List<java.util.List<Key>> withNumpadReturn(java.util.List<java.util.List<Key>> rows) {
        java.util.List<Key> last = rows.get(rows.size() - 1);
        for (int i = 0; i < last.size(); i++) {
            Key k = last.get(i);
            if (k.code == Key.SYMBOL) last.set(i, Key.fn(Key.SYMBOL, "123", k.width));
        }
        return rows;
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
        if (korean || symbols || numpad || !autoCap || shift == 2) return;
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
                if (numpad) {                       // 숫자 패드 → 기호
                    numpad = false;
                    symbols = true;
                } else if (symbols && numberField && numpadOn) {   // 기호 → 숫자 패드
                    symbols = false;
                    numpad = true;
                } else {
                    symbols = !symbols;
                }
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
                numpad = false;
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
            if (HangulComposer.isVowel(s.charAt(0)) && fixDoubleTap(ic, s.charAt(0))) {
                updateShiftAfterType();
                return;
            }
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
        updateShiftAfterType();
    }

    private void updateShiftAfterType() {
        if (shift == 1 && keyboard != null && keyboard.isShiftHeld()) {
            shiftChorded = true;   // ⇧ 를 누른 채 치는 중: 뗄 때까지 유지
        } else if (shift == 1) {
            shift = 0;
            autoShifted = false;
            refresh(false);
        }
        updateAutoShift();
    }

    /**
     * 같은 자음을 두 번 쳐서 쌍자음을 쓰려 한 경우를 바로잡는다: 늑 + ㄱ + ㅣ → 느끼.
     * 나눈 쪽(늑기)이 말이 안 되고 쌍자음 쪽(느끼)이 사전에 있을 때만. (오타 자동 수정이 켜져 있을 때)
     */
    private boolean fixDoubleTap(InputConnection ic, char v) {
        if (!autocorrectOn || !dictReady || !fieldSuggest || Layouts.KO_CHEONJIIN.equals(koLayout)) return false;
        String comp = hangul.composing();
        if (comp.length() != 1 || HangulComposer.CHO.indexOf(comp.charAt(0)) < 0) return false;
        CharSequence b = ic.getTextBeforeCursor(40, 0);
        if (b == null || b.length() < 2 || b.charAt(b.length() - 1) != comp.charAt(0)) return false;
        String[] r = HangulComposer.doubleReadings(b.charAt(b.length() - 2), comp.charAt(0), v);
        if (r == null) return false;
        int i = b.length() - 2;
        while (i > 0 && Character.isLetter(b.charAt(i - 1))) i--;
        String head = b.subSequence(i, b.length() - 2).toString();
        if (dict.hasPrefix(Dictionary.keysOf(head + r[0], true), true)
                || !dict.hasPrefix(Dictionary.keysOf(head + r[1], true), true)) return false;
        ic.beginBatchEdit();
        ic.setComposingText("", 1);
        ic.deleteSurroundingText(1, 0);
        ic.commitText(r[2], 1);
        hangul.reset();
        hangul.input(doubleOf(comp.charAt(0)));
        hangul.input(v);
        ic.setComposingText(hangul.composing(), 1);
        ic.endBatchEdit();
        return true;
    }

    private static char doubleOf(char c) {
        int i = "ㄱㄷㅂㅅㅈ".indexOf(c);
        return i < 0 ? c : "ㄲㄸㅃㅆㅉ".charAt(i);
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

    /** ㄱㄱ+모음: 쓰던 단어에 이어 사전에 있는 쪽을 고른다(학교 / 느끼). 모르면 나눈다 */
    private boolean keepWholeDouble(String whole, String split) {
        if (!dictReady) return false;
        InputConnection ic = getCurrentInputConnection();
        String w = ic == null ? null : currentWord(ic);
        String before = w == null || w.isEmpty() ? "" : w.substring(0, w.length() - 1);   // 조합 중인 글자 빼고
        boolean wOk = dict.hasPrefix(Dictionary.keysOf(before + whole, true), true);
        boolean sOk = dict.hasPrefix(Dictionary.keysOf(before + split, true), true);
        return wOk && !sOk;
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
        shortcutToken = null;
        if (ic != null && !passwordField && panelIcon == 0 && !numpad && !shortcuts.isEmpty()) {
            CharSequence after = ic.getTextAfterCursor(1, 0);
            String token = Shortcuts.tokenBefore(ic.getTextBeforeCursor(40, 0));
            java.util.List<String> m = after != null && after.length() > 0 && !Character.isWhitespace(after.charAt(0))
                    ? java.util.Collections.emptyList() : shortcuts.match(token);
            if (!m.isEmpty()) {
                ++suggestSeq;
                shortcutToken = token;
                shownWords = new String[]{token, m.get(0), m.size() > 1 ? m.get(1) : ""};
                toolbar.setSuggestions(shownWords, true);
                return;
            }
        }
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
        if (shortcutToken != null) {   // 상용구: 줄임말을 펼친 글로 바꾼다
            String token = shortcutToken;
            shortcutToken = null;
            CharSequence b = ic.getTextBeforeCursor(token.length(), 0);
            ic.beginBatchEdit();
            if (b != null && b.toString().equals(token)) ic.deleteSurroundingText(token.length(), 0);
            boolean space = field == Layouts.FIELD_NORMAL && !word.isEmpty()
                    && !Character.isWhitespace(word.charAt(word.length() - 1));
            ic.commitText(index == 0 ? word + " " : (space ? word + " " : word), 1);
            ic.endBatchEdit();
            acReplacement = null;
            return;
        }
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

    // ───────────────────────── ⌫ 밀어서 지우기 ─────────────────────────

    @Override
    public void onDeleteSwipe(int words) {
        InputConnection ic = getCurrentInputConnection();
        if (ic == null) return;
        if (words <= 0) {   // 다시 오른쪽으로 돌아옴: 선택을 풀고 처음 자리로
            if (dsAnchor >= 0) ic.setSelection(dsAnchor, dsAnchor);
            dsAnchor = -1;
            dsWords = 0;
            return;
        }
        if (dsAnchor < 0) {
            commitComposing();
            cheonjiin.reset();
            ic.finishComposingText();
            android.view.inputmethod.ExtractedText et =
                    ic.getExtractedText(new android.view.inputmethod.ExtractedTextRequest(), 0);
            if (et == null || et.selectionEnd < 0) return;
            dsAnchor = et.startOffset + Math.max(et.selectionStart, et.selectionEnd);
        }
        CharSequence before = ic.getTextBeforeCursor(2000, 0);
        // 선택이 생긴 뒤에는 '커서 앞'이 선택 시작점 앞이 되므로, 처음 자리 기준으로 다시 잰다
        CharSequence sel = ic.getSelectedText(0);
        String text = (before == null ? "" : before.toString()) + (sel == null ? "" : sel.toString());
        int len = wordsBackLength(text, words);
        dsWords = words;
        ic.setSelection(dsAnchor - len, dsAnchor);
    }

    @Override
    public void onDeleteSwipeEnd() {
        InputConnection ic = getCurrentInputConnection();
        if (ic != null && dsAnchor >= 0 && dsWords > 0) {
            CharSequence sel = ic.getSelectedText(0);
            if (!TextUtils.isEmpty(sel)) ic.commitText("", 1);
        }
        dsAnchor = -1;
        dsWords = 0;
        updateAutoShift();
    }

    /** 글 끝에서 단어 n 개(앞쪽 띄어쓰기 포함)의 길이 */
    static int wordsBackLength(CharSequence s, int n) {
        int i = s.length();
        for (int k = 0; k < n && i > 0; k++) {
            while (i > 0 && Character.isWhitespace(s.charAt(i - 1))) i--;
            while (i > 0 && !Character.isWhitespace(s.charAt(i - 1))) i--;
        }
        return s.length() - i;
    }

    // ───────────────────────── 떠 있는 자판 ─────────────────────────

    /** 떠 있는 자판 위쪽의 손잡이: 끌어서 옮긴다 */
    private final class HandleView extends View {
        private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private float lastX, lastY;

        HandleView(Context c) {
            super(c);
            setContentDescription("자판 옮기기");
        }

        @Override
        protected void onDraw(android.graphics.Canvas c) {
            float d = getResources().getDisplayMetrics().density;
            paint.setColor(theme.subText);
            float w = 40 * d, h = 4 * d, cx = getWidth() / 2f, cy = getHeight() / 2f + d;
            c.drawRoundRect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, h, h, paint);
        }

        @Override
        @android.annotation.SuppressLint("ClickableViewAccessibility")
        public boolean onTouchEvent(android.view.MotionEvent e) {
            switch (e.getActionMasked()) {
                case android.view.MotionEvent.ACTION_DOWN:
                    lastX = e.getRawX();
                    lastY = e.getRawY();
                    return true;
                case android.view.MotionEvent.ACTION_MOVE:
                    moveFloating(e.getRawX() - lastX, e.getRawY() - lastY);
                    lastX = e.getRawX();
                    lastY = e.getRawY();
                    return true;
                case android.view.MotionEvent.ACTION_UP:
                case android.view.MotionEvent.ACTION_CANCEL:
                    prefs.edit().putFloat(Prefs.FLOAT_X, floatX).putFloat(Prefs.FLOAT_Y, floatY).apply();
                    return true;
                default:
                    return true;
            }
        }
    }

    private float density() {
        return getResources().getDisplayMetrics().density;
    }

    /** 떠 있음 ↔ 바닥에 붙음 에 맞게 창 구성을 바꾼다 */
    private void applyFloating() {
        if (frame == null || root == null) return;
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) root.getLayoutParams();
        if (floating) {
            int w = (int) Math.max(400 * dm.density, Math.min(dm.widthPixels * 0.6f, 560 * dm.density));
            lp.width = Math.min(w, dm.widthPixels);
            lp.gravity = android.view.Gravity.TOP | android.view.Gravity.LEFT;
            frame.setMinimumHeight((int) (dm.heightPixels * 0.85f));
            handle.setVisibility(View.VISIBLE);
            root.setElevation(10 * dm.density);
        } else {
            lp.width = ViewGroup.LayoutParams.MATCH_PARENT;
            lp.gravity = android.view.Gravity.BOTTOM;
            lp.leftMargin = 0;
            lp.topMargin = 0;
            frame.setMinimumHeight(0);
            handle.setVisibility(View.GONE);
            root.setElevation(0);
        }
        root.setLayoutParams(lp);
        applyRootBackground();
        applyBottomPadding();
        if (toolbar != null) toolbar.setFloating(floating);
    }

    private void applyRootBackground() {
        if (root == null) return;
        if (floating) {
            android.graphics.drawable.GradientDrawable g = new android.graphics.drawable.GradientDrawable();
            g.setColor(theme.background);
            g.setCornerRadius(16 * density());
            g.setStroke((int) Math.max(1, density()), theme.subText & 0x33FFFFFF);
            root.setBackground(g);
            root.setClipToOutline(true);
        } else {
            root.setBackgroundColor(theme.background);
            root.setClipToOutline(false);
        }
    }

    /** 화면 아래쪽 바와 겹치지 않는 범위에서 저장해 둔 위치에 놓는다 */
    private void placeFloating() {
        if (!floating || frame == null || root.getWidth() == 0 || frame.getHeight() == 0) return;
        int maxX = Math.max(0, frame.getWidth() - root.getWidth());
        int bottomBar = Math.max(insetBottom, overlapBottomFloating());
        int maxY = Math.max(0, frame.getHeight() - root.getHeight() - bottomBar);
        int x = Math.round(floatX * maxX), y = Math.round(floatY * maxY);
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) root.getLayoutParams();
        if (lp.leftMargin != x || lp.topMargin != y) {
            lp.leftMargin = x;
            lp.topMargin = y;
            root.setLayoutParams(lp);
        }
    }

    /** 떠 있을 때 화면 맨 아래 바의 높이 */
    private int overlapBottomFloating() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return 0;
        android.view.WindowManager wm = getSystemService(android.view.WindowManager.class);
        if (wm == null) return 0;
        return wm.getCurrentWindowMetrics().getWindowInsets()
                .getInsets(WindowInsets.Type.navigationBars() | WindowInsets.Type.tappableElement()).bottom;
    }

    private void moveFloating(float dx, float dy) {
        if (frame == null) return;
        int maxX = Math.max(1, frame.getWidth() - root.getWidth());
        int maxY = Math.max(1, frame.getHeight() - root.getHeight() - Math.max(insetBottom, overlapBottomFloating()));
        FrameLayout.LayoutParams lp = (FrameLayout.LayoutParams) root.getLayoutParams();
        floatX = Math.max(0f, Math.min(1f, (lp.leftMargin + dx) / maxX));
        floatY = Math.max(0f, Math.min(1f, (lp.topMargin + dy) / maxY));
        placeFloating();
    }

    private void toggleFloating() {
        if (hwMode) return;
        floating = !floating;
        prefs.edit().putBoolean(Prefs.FLOATING, floating).apply();
        applyFloating();
        loadSettings();
        refresh(true);
    }

    @Override
    public void onComputeInsets(Insets outInsets) {
        super.onComputeInsets(outInsets);
        if (!floating || frame == null || root == null || !root.isShown() || getWindow() == null) return;
        // 떠 있을 때: 앱 화면은 줄이지 않고, 자판이 있는 곳만 터치를 받는다(나머지는 앱으로)
        View decor = getWindow().getWindow().getDecorView();
        int h = decor.getHeight();
        outInsets.contentTopInsets = h;
        outInsets.visibleTopInsets = h;
        int[] loc = new int[2];
        root.getLocationInWindow(loc);
        outInsets.touchableInsets = Insets.TOUCHABLE_INSETS_REGION;
        outInsets.touchableRegion.set(loc[0], loc[1], loc[0] + root.getWidth(), loc[1] + root.getHeight());
    }

    // ───────────────────────── 외장 키보드 ─────────────────────────

    private boolean hardKeyboard() {
        android.content.res.Configuration c = getResources().getConfiguration();
        return c.keyboard != android.content.res.Configuration.KEYBOARD_NOKEYS
                && c.hardKeyboardHidden == android.content.res.Configuration.HARDKEYBOARDHIDDEN_NO;
    }

    @Override
    public boolean onEvaluateInputViewShown() {
        if (hardKeyboard() && prefs != null && prefs.getBoolean(Prefs.HW_BAR, true)) return true;
        return super.onEvaluateInputViewShown();
    }

    /** 외장 키보드가 있으면 화면 자판을 접고 도구 막대(언어 표시)만 둔다 */
    private void updateHwMode() {
        hwMode = hardKeyboard() && prefs.getBoolean(Prefs.HW_BAR, true);
        if (hwMode) {   // 외장 키보드는 일반 두벌식 규칙으로
            hangul.setDanmoeum(false);
            hangul.setDoubleConsonant(false);
            if (floating) {
                floating = false;
                applyFloating();
            }
        }
        updateHwStatus();
    }

    /** 가운데 안내: 외장 키보드 언어 표시, 아니면 새 버전 알림 */
    private void updateHwStatus() {
        if (toolbar == null) return;
        if (hwMode) {
            toolbar.setStatus((korean ? "한국어" : "English") + "  ·  한/영 키 또는 Shift+Space 로 바꾸기", false);
            return;
        }
        Updater.Release r = prefs.getBoolean(Prefs.AUTO_UPDATE, true) ? Updater.remembered(this) : null;
        toolbar.setStatus(r == null ? null : "새 버전 " + r.version + " · 눌러서 업데이트", r != null);
    }

    /** 하루 한 번 새 버전을 확인한다(작업 스레드) */
    private void maybeCheckUpdate() {
        if (!prefs.getBoolean(Prefs.AUTO_UPDATE, true)) return;
        long last = prefs.getLong(Prefs.UPDATE_CHECKED, 0);
        if (System.currentTimeMillis() - last < Updater.CHECK_EVERY_MS) return;
        prefs.edit().putLong(Prefs.UPDATE_CHECKED, System.currentTimeMillis()).apply();
        worker.execute(() -> {
            try {
                Updater.checkAndRemember(this);
                main.post(this::updateHwStatus);
            } catch (Exception ignored) {
                // 인터넷이 없으면 다음에 다시
            }
        });
    }

    @Override
    public void onStatusTap() {
        if (hwMode) return;
        commitComposing();
        requestHideSelf(0);
        android.content.Intent i = new android.content.Intent(this, SettingsActivity.class);
        i.putExtra(SettingsActivity.EXTRA_UPDATE, true);
        i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(i);
    }

    private static final String HW_JAMO = "ㅁㅠㅊㅇㄷㄹㅎㅗㅑㅓㅏㅣㅡㅜㅐㅔㅂㄱㄴㅅㅕㅍㅈㅌㅛㅋ";   // a~z
    private static final String HW_JAMO_SHIFT = "ㅁㅠㅊㅇㄸㄹㅎㅗㅑㅓㅏㅣㅡㅜㅒㅖㅃㄲㄴㅆㅕㅍㅉㅌㅛㅋ";

    /** 외장 키보드 글쇠 → 두벌식 자모 (해당 없으면 0) */
    static char hwJamo(int keyCode, boolean shift) {
        if (keyCode < KeyEvent.KEYCODE_A || keyCode > KeyEvent.KEYCODE_Z) return 0;
        return (shift ? HW_JAMO_SHIFT : HW_JAMO).charAt(keyCode - KeyEvent.KEYCODE_A);
    }

    private static boolean isLangKey(int keyCode, KeyEvent e) {
        return keyCode == KeyEvent.KEYCODE_LANGUAGE_SWITCH || keyCode == KeyEvent.KEYCODE_KANA
                || (keyCode == KeyEvent.KEYCODE_SPACE && e.isShiftPressed() && !e.isCtrlPressed()
                && !e.isAltPressed() && !e.isMetaPressed());
    }

    private boolean fromHardware(KeyEvent e) {
        return e.getDeviceId() != android.view.KeyCharacterMap.VIRTUAL_KEYBOARD && getCurrentInputConnection() != null;
    }

    private static boolean plainOrShift(KeyEvent e) {
        return !e.isCtrlPressed() && !e.isAltPressed() && !e.isMetaPressed() && !e.isFunctionPressed();
    }

    private void hwToggleLanguage() {
        hwFinishComposing();
        korean = !korean;
        prefs.edit().putBoolean(Prefs.KOREAN, korean).apply();
        symbols = false;
        numpad = false;
        shift = 0;
        updateHwStatus();
        refresh(false);
    }

    private void hwFinishComposing() {
        InputConnection ic = getCurrentInputConnection();
        if (hangul.isComposing() || cheonjiin.isActive()) {
            cheonjiin.reset();
            if (ic != null) ic.finishComposingText();
        }
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent e) {
        if (!fromHardware(e)) return super.onKeyDown(keyCode, e);
        if (keyCode == KeyEvent.KEYCODE_ALT_RIGHT) {   // 한국어 자판의 한/영 키는 오른쪽 Alt 로 오는 경우가 많다
            if (e.getRepeatCount() == 0) altRightAlone = true;
            return true;
        }
        altRightAlone = false;
        if (isLangKey(keyCode, e)) {
            if (e.getRepeatCount() == 0) hwToggleLanguage();
            return true;
        }
        InputConnection ic = getCurrentInputConnection();
        char j = korean && plainOrShift(e) ? hwJamo(keyCode, e.isShiftPressed()) : 0;
        if (j != 0) {
            String done = hangul.input(j);
            ic.beginBatchEdit();
            if (!done.isEmpty()) ic.commitText(done, 1);
            ic.setComposingText(hangul.composing(), 1);
            ic.endBatchEdit();
            return true;
        }
        if (keyCode == KeyEvent.KEYCODE_DEL && hangul.isComposing() && plainOrShift(e)) {
            hangul.backspace();
            String comp = hangul.composing();
            if (comp.isEmpty()) ic.commitText("", 1);
            else ic.setComposingText(comp, 1);
            return true;
        }
        if (!KeyEvent.isModifierKey(keyCode)) hwFinishComposing();   // 다른 키(스페이스·숫자·방향키 등)는 글자를 끝내고 앱으로
        return super.onKeyDown(keyCode, e);
    }

    @Override
    public boolean onKeyUp(int keyCode, KeyEvent e) {
        if (!fromHardware(e)) return super.onKeyUp(keyCode, e);
        if (keyCode == KeyEvent.KEYCODE_ALT_RIGHT) {
            if (altRightAlone) hwToggleLanguage();
            altRightAlone = false;
            return true;
        }
        if (isLangKey(keyCode, e)) return true;
        if (korean && plainOrShift(e) && hwJamo(keyCode, false) != 0) return true;
        return super.onKeyUp(keyCode, e);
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
            case Icons.FLOAT:
                showKeyboard();
                toggleFloating();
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
        if (h <= 0) h = (int) (Prefs.rowHeightDp(this) * density() * 5);
        content.setVisibility(View.VISIBLE);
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
        content.setVisibility(hwMode ? View.GONE : View.VISIBLE);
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

    /** 고정한 글이 먼저, 그다음 최근 복사한 글 */
    @Override
    public List<String> clips() {
        ArrayList<String> out = new ArrayList<>(pinned);
        for (String c : clips) if (!pinned.contains(c)) out.add(c);
        return out;
    }

    @Override
    public void removeClip(String s) {
        clips.remove(s);
        pinned.remove(s);
        saveClips();
        savePinned();
    }

    /** 모두 지우기: 고정한 글은 남긴다 */
    @Override
    public void clearClips() {
        clips.clear();
        saveClips();
    }

    @Override
    public boolean isPinned(String s) {
        return pinned.contains(s);
    }

    @Override
    public void togglePin(String s) {
        if (!pinned.remove(s)) pinned.add(0, s);
        savePinned();
    }

    private void loadPinned() {
        pinned.clear();
        try {
            JSONArray a = new JSONArray(prefs.getString(Prefs.CLIPS_PINNED, "[]"));
            for (int i = 0; i < a.length(); i++) pinned.add(a.getString(i));
        } catch (Exception ignored) {
            // 저장 값이 깨졌으면 비운다
        }
    }

    private void savePinned() {
        prefs.edit().putString(Prefs.CLIPS_PINNED, new JSONArray(pinned).toString()).apply();
    }
}
