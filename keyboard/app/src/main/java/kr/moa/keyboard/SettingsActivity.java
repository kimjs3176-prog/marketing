package kr.moa.keyboard;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.os.Bundle;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.InputMethodInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

/** 앱 아이콘을 누르면 열리는 설정 화면 */
public final class SettingsActivity extends Activity {

    /** 키보드의 '새 버전' 알림을 눌러 열었을 때: 바로 업데이트 시작 */
    public static final String EXTRA_UPDATE = "update";

    private TextView updateStatus;
    private Button updateButton;
    private Updater.Release found;
    private boolean installing;

    private SharedPreferences prefs;
    private TextView step1Status, step2Status;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        prefs = Prefs.get(this);

        ScrollView scroll = new ScrollView(this);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int pad = px(24);
        col.setPadding(pad, pad, pad, pad * 2);
        scroll.addView(col);

        // 가운데 정렬된 읽기 좋은 폭(태블릿)
        LinearLayout.LayoutParams wrap = new LinearLayout.LayoutParams(
                Math.min(px(720), getResources().getDisplayMetrics().widthPixels - pad * 2),
                ViewGroup.LayoutParams.WRAP_CONTENT);
        wrap.gravity = android.view.Gravity.CENTER_HORIZONTAL;
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        col.addView(body, wrap);

        title(body, "모아 키보드", 28);
        note(body, "태블릿용 한글·영문 키보드");

        section(body, "시작하기");
        step1Status = note(body, "");
        Button b1 = button(body, "1단계 · 설정에서 ‘모아 키보드’ 켜기");
        b1.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_INPUT_METHOD_SETTINGS)));
        step2Status = note(body, "");
        Button b2 = button(body, "2단계 · 사용할 키보드로 선택하기");
        b2.setOnClickListener(v -> {
            InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
            imm.showInputMethodPicker();
        });
        EditText test = new EditText(this);
        test.setHint("여기를 눌러 입력해 보세요");
        test.setMinLines(2);
        body.addView(test, lp(8));

        section(body, "자판");
        radio(body, "한글 입력 방식", Prefs.KO_LAYOUT, Layouts.KO_QWERTY,
                new String[]{Layouts.KO_QWERTY, Layouts.KO_DANMOEUM, Layouts.KO_CHEONJIIN},
                new String[]{"쿼티(두벌식)", "쿼티(단모음)", "천지인"});
        note(body, "단모음: 같은 키를 두 번 누르면 ㅏ→ㅑ, ㅗ→ㅛ, ㄱ→ㄲ, ㅅ→ㅆ\n"
                + "천지인: ㅣㆍㅡ 로 모음을 만들고, 자음 키를 거듭 누르면 ㄱ→ㅋ→ㄲ. 같은 자음을 이어 쓰려면 스페이스로 끊습니다.");

        toggle(body, "길게 눌러 쌍자음", "ㄱ 을 길게 누르면 ㄲ, ㅐ 는 ㅒ (키 오른쪽 위에 ㄲ 로 표시)",
                Prefs.LONG_DOUBLE, true);
        toggle(body, "같은 자음 두 번 → 쌍자음", "ㄱㄱ → ㄲ, ㅅㅅ → ㅆ (받침도: 가ㅅㅅ → 갔). 쿼티(두벌식)에서",
                Prefs.DOUBLE_TAP, false);
        note(body, "⇧ 를 누른 채로 치면 손을 뗄 때까지 계속 쌍자음이 들어갑니다.");

        section(body, "모양");
        radio(body, "테마", Prefs.THEME, "system",
                new String[]{"system", "light", "dark"},
                new String[]{"시스템 설정 따르기", "밝게", "어둡게"});
        radio(body, "키보드 높이", Prefs.HEIGHT, "normal",
                new String[]{"small", "normal", "large"},
                new String[]{"낮게", "보통", "높게"});
        radioInt(body, "자판 아래 여백 더하기 (내비게이션 바에 가릴 때)", Prefs.EXTRA_BOTTOM,
                new int[]{0, 16, 32, 48}, new String[]{"자동", "+16", "+32", "+48"});
        toggle(body, "숫자 줄 표시", "자판 맨 위에 1~0 줄을 둡니다", Prefs.NUMBER_ROW, true);
        toggle(body, "영문 자판에 한글 표시", "영문 키 오른쪽 아래에 같은 자리 한글 자모를 작게 보여 줍니다",
                Prefs.KO_ON_EN, true);

        section(body, "상용구");
        note(body, "줄임말을 치면 추천 줄에 등록한 글이 뜹니다. 눌러서 넣으세요. (예: ㅇㄴ → 안녕하세요, @@ → 이메일 주소)");
        shortcutEditor(body);

        section(body, "타자 편하게");
        toggle(body, "분리형 자판 (엄지 타자용)", "태블릿을 두 손으로 들고 엄지로 칠 때 자판을 좌우로 가릅니다(천지인 제외)",
                Prefs.SPLIT, false);
        toggle(body, "내 타자 습관 익히기", "키를 평소 조금 아래·옆으로 누르는 버릇을 익혀 맞춰 줍니다",
                Prefs.TOUCH_LEARN, true);
        toggle(body, "⌫ 밀어서 단어 지우기", "⌫ 를 누른 채 왼쪽으로 밀면 단어 단위로 선택되고, 손을 떼면 지워집니다",
                Prefs.DELETE_SWIPE, true);
        toggle(body, "숫자 칸에서 숫자 패드", "전화번호·숫자 입력 칸에서는 큰 숫자 키를 보여 줍니다",
                Prefs.NUMPAD, true);
        toggle(body, "떠 있는 작은 자판", "자판을 작게 띄워 화면 어디로든 옮깁니다(손잡이를 끌기). 도구 막대 아이콘으로도 켜고 끕니다",
                Prefs.FLOATING, false);
        toggle(body, "외장 키보드 연결 시 막대만 표시", "블루투스 키보드를 쓰면 화면 자판을 접고 언어 표시 막대만 둡니다. 한/영 키·오른쪽 Alt·Shift+Space 로 언어 전환",
                Prefs.HW_BAR, true);
        radioInt(body, "길게 누르기 (기호 입력) 시간", Prefs.LONG_PRESS,
                new int[]{300, 450, 600}, new String[]{"짧게", "보통", "길게"}, 450);
        note(body, "천천히 누를 때 글자 대신 기호가 들어가면 '길게'로 바꿔 보세요.");

        section(body, "오타 보완");
        toggle(body, "단어 추천 표시", "입력 중인 단어의 추천·자동 완성을 키보드 위 줄에 보여 줍니다",
                Prefs.SUGGEST, true);
        toggle(body, "오타 자동 수정", "스페이스·문장부호를 누를 때 오타를 고칩니다. 바로 ⌫ 를 누르면 원래대로 돌아갑니다",
                Prefs.AUTOCORRECT, true);
        Button forget = button(body, "익힌 단어 모두 지우기");
        forget.setOnClickListener(v -> {
            prefs.edit().remove(Prefs.USER_WORDS).putLong(Prefs.USER_WORDS_RESET, System.currentTimeMillis()).apply();
            android.widget.Toast.makeText(this, "익힌 단어를 지웠습니다", android.widget.Toast.LENGTH_SHORT).show();
        });

        section(body, "입력");
        toggle(body, "키 누를 때 진동", null, Prefs.VIBRATE, true);
        toggle(body, "키 누를 때 소리", null, Prefs.SOUND, false);
        toggle(body, "영문 첫 글자 자동 대문자", null, Prefs.AUTO_CAP, true);
        toggle(body, "스페이스 두 번 → 마침표", "스페이스를 두 번 누르면 ‘. ’ 을 넣습니다", Prefs.DOUBLE_SPACE, true);

        section(body, "업데이트");
        updateStatus = note(body, "지금 버전: " + Updater.currentVersion(this));
        toggle(body, "새 버전 자동 확인", "하루 한 번 새 버전이 있는지 보고, 있으면 키보드 위 줄에 알려 줍니다. 설치할 때는 확인을 한 번 누릅니다(익힌 단어·설정은 그대로)",
                Prefs.AUTO_UPDATE, true);
        updateButton = button(body, "지금 새 버전 확인");
        updateButton.setOnClickListener(v -> {
            if (found != null) startUpdate(found);
            else checkUpdate(false);
        });

        section(body, "사용 팁");
        note(body, "• 키를 길게 누르면 오른쪽 위에 작게 보이는 숫자·기호가 입력됩니다.\n"
                + "• 스페이스 바를 누른 채 좌우로 밀면 커서가 움직입니다.\n"
                + "• 한/영 키로 언어를 바꾸고, 길게 누르면 다른 키보드로 바꿀 수 있습니다.\n"
                + "• ⇧ 를 한 번 누르면 한 글자만, 두 번 누르면 계속 쌍자음·대문자로 입력됩니다.\n"
                + "• 글을 쓰는 중에는 위쪽 줄에 추천 단어가 나옵니다. 가운데가 가장 알맞은 단어이고, 파란색이면 스페이스를 누를 때 그 단어로 고쳐집니다.\n"
                + "• 자주 쓰는 말은 키보드가 익혀서 점점 잘 추천합니다(기기 안에만 저장).\n"
                + "• 위쪽 도구 막대: 이모지, 클립보드(복사한 글 모음, 📌 로 고정), 텍스트 편집(커서·선택·복사·붙여넣기), 떠 있는 자판, 설정, 키보드 숨기기.");

        section(body, "사전 출처");
        note(body, "단어 사전: wordfreq 3.1.1 (Robyn Speer) 영어·한국어 빈도 목록, CC BY-SA 4.0");

        setContentView(scroll);
        if (getIntent().getBooleanExtra(EXTRA_UPDATE, false)) {
            scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
            checkUpdate(true);
        }
    }

    // ───────────────────────── 업데이트 ─────────────────────────

    private void checkUpdate(boolean installIfFound) {
        updateStatus.setText("새 버전을 확인하는 중…");
        updateButton.setEnabled(false);
        new Thread(() -> {
            try {
                Updater.Release r = Updater.checkAndRemember(this);
                runOnUiThread(() -> {
                    found = r;
                    updateButton.setEnabled(true);
                    if (r == null) {
                        updateStatus.setText("지금 버전 " + Updater.currentVersion(this) + " 이 최신입니다.");
                        updateButton.setText("지금 새 버전 확인");
                    } else {
                        updateStatus.setText("새 버전 " + r.version + " 이 있습니다. (지금 " + Updater.currentVersion(this) + ")");
                        updateButton.setText("새 버전 " + r.version + " 설치");
                        if (installIfFound) startUpdate(r);
                    }
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    updateButton.setEnabled(true);
                    updateStatus.setText("확인하지 못했습니다. 인터넷 연결을 확인해 주세요.");
                });
            }
        }).start();
    }

    private void startUpdate(Updater.Release r) {
        if (installing) return;
        if (!getPackageManager().canRequestPackageInstalls()) {
            android.widget.Toast.makeText(this, "‘이 출처의 앱 설치 허용’을 켠 뒤 돌아와서 다시 눌러 주세요",
                    android.widget.Toast.LENGTH_LONG).show();
            startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    android.net.Uri.parse("package:" + getPackageName())));
            return;
        }
        installing = true;
        updateButton.setEnabled(false);
        updateStatus.setText("새 버전 " + r.version + " 내려받는 중…");
        new Thread(() -> Updater.install(this, r, new Updater.Progress() {
            @Override
            public void onProgress(int percent) {
                runOnUiThread(() -> updateStatus.setText(percent < 0 ? "내려받는 중…"
                        : percent >= 100 ? "설치 준비 중… 확인 창이 뜨면 ‘업데이트’를 누르세요"
                        : "새 버전 " + r.version + " 내려받는 중… " + percent + "%"));
            }

            @Override
            public void onError(String message) {
                runOnUiThread(() -> {
                    installing = false;
                    updateButton.setEnabled(true);
                    updateStatus.setText("업데이트하지 못했습니다: " + message);
                });
            }
        })).start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshStatus();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) refreshStatus(); // 키보드 선택 창을 닫고 돌아왔을 때
    }

    private void refreshStatus() {
        InputMethodManager imm = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        boolean enabled = false;
        for (InputMethodInfo info : imm.getEnabledInputMethodList()) {
            if (info.getPackageName().equals(getPackageName())) enabled = true;
        }
        String def = Settings.Secure.getString(getContentResolver(), Settings.Secure.DEFAULT_INPUT_METHOD);
        boolean selected = def != null && def.startsWith(getPackageName() + "/");
        step1Status.setText(enabled ? "✅ 켜져 있습니다" : "⬜ 아직 켜지지 않았습니다");
        step2Status.setText(selected ? "✅ 지금 모아 키보드를 쓰고 있습니다" : "⬜ 다른 키보드가 선택되어 있습니다");
    }

    // ───────────────────────── 상용구 편집 ─────────────────────────

    private void shortcutEditor(LinearLayout parent) {
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        parent.addView(list, lp(4));

        LinearLayout addRow = new LinearLayout(this);
        addRow.setOrientation(LinearLayout.HORIZONTAL);
        EditText key = new EditText(this);
        key.setHint("줄임말");
        key.setSingleLine(true);
        EditText text = new EditText(this);
        text.setHint("펼칠 글");
        Button add = new Button(this);
        add.setText("추가");
        addRow.addView(key, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        addRow.addView(text, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 2.2f));
        addRow.addView(add, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        parent.addView(addRow, lp(4));

        Runnable[] redraw = new Runnable[1];
        redraw[0] = () -> {
            list.removeAllViews();
            Shortcuts sc = Shortcuts.parse(prefs.getString(Prefs.SHORTCUTS, "{}"));
            if (sc.isEmpty()) {
                TextView none = new TextView(this);
                none.setText("등록한 상용구가 없습니다.");
                none.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                none.setAlpha(0.6f);
                list.addView(none, lp(2));
            }
            for (java.util.Map.Entry<String, String> e : sc.all().entrySet()) {
                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(android.view.Gravity.CENTER_VERTICAL);
                TextView t = new TextView(this);
                t.setText(e.getKey() + "  →  " + e.getValue());
                t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
                t.setMaxLines(2);
                t.setEllipsize(android.text.TextUtils.TruncateAt.END);
                Button del = new Button(this);
                del.setText("삭제");
                final String k = e.getKey();
                del.setOnClickListener(v -> {
                    Shortcuts cur = Shortcuts.parse(prefs.getString(Prefs.SHORTCUTS, "{}"));
                    cur.remove(k);
                    prefs.edit().putString(Prefs.SHORTCUTS, cur.toJson()).apply();
                    redraw[0].run();
                });
                row.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
                row.addView(del);
                list.addView(row, lp(2));
            }
        };
        add.setOnClickListener(v -> {
            String k = key.getText().toString().trim();
            String val = text.getText().toString();
            if (k.isEmpty() || val.trim().isEmpty()) {
                android.widget.Toast.makeText(this, "줄임말과 펼칠 글을 모두 적어 주세요", android.widget.Toast.LENGTH_SHORT).show();
                return;
            }
            if (k.contains(" ")) {
                android.widget.Toast.makeText(this, "줄임말에는 띄어쓰기를 넣을 수 없습니다", android.widget.Toast.LENGTH_SHORT).show();
                return;
            }
            Shortcuts cur = Shortcuts.parse(prefs.getString(Prefs.SHORTCUTS, "{}"));
            cur.put(k, val);
            prefs.edit().putString(Prefs.SHORTCUTS, cur.toJson()).apply();
            key.setText("");
            text.setText("");
            redraw[0].run();
        });
        redraw[0].run();
    }

    // ───────────────────────── 화면 조각 ─────────────────────────

    private int px(float dp) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, dp, getResources().getDisplayMetrics());
    }

    private LinearLayout.LayoutParams lp(float topDp) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.topMargin = px(topDp);
        return p;
    }

    private void title(LinearLayout parent, String s, float sp) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        parent.addView(t, lp(0));
    }

    private void section(LinearLayout parent, String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setTextColor(0xFF2F6FED);
        parent.addView(t, lp(28));
    }

    private TextView note(LinearLayout parent, String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        t.setLineSpacing(0, 1.3f);
        parent.addView(t, lp(6));
        return t;
    }

    private Button button(LinearLayout parent, String s) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        parent.addView(b, lp(4));
        return b;
    }

    private void toggle(LinearLayout parent, String label, String desc, String key, boolean def) {
        Switch s = new Switch(this);
        s.setText(desc == null ? label : label + "\n" + desc);
        s.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        s.setChecked(prefs.getBoolean(key, def));
        s.setPadding(0, px(10), 0, px(10));
        s.setOnCheckedChangeListener((v, on) -> prefs.edit().putBoolean(key, on).apply());
        parent.addView(s, lp(2));
    }

    private void radioInt(LinearLayout parent, String label, String key, int[] values, String[] labels) {
        radioInt(parent, label, key, values, labels, values[0]);
    }

    private void radioInt(LinearLayout parent, String label, String key, int[] values, String[] labels, int def) {
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        parent.addView(t, lp(12));
        RadioGroup g = new RadioGroup(this);
        g.setOrientation(RadioGroup.HORIZONTAL);
        int cur = prefs.getInt(key, def);
        for (int i = 0; i < values.length; i++) {
            RadioButton r = new RadioButton(this);
            r.setId(View.generateViewId());
            r.setText(labels[i]);
            r.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
            r.setPadding(px(4), 0, px(20), 0);
            final int value = values[i];
            g.addView(r);
            if (value == cur) r.setChecked(true);
            r.setOnCheckedChangeListener((v, on) -> {
                if (on) prefs.edit().putInt(key, value).apply();
            });
        }
        parent.addView(g, lp(2));
    }

    private void radio(LinearLayout parent, String label, String key, String def, String[] values, String[] labels) {
        TextView t = new TextView(this);
        t.setText(label);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        parent.addView(t, lp(12));
        RadioGroup g = new RadioGroup(this);
        g.setOrientation(RadioGroup.HORIZONTAL);
        String cur = prefs.getString(key, def);
        for (int i = 0; i < values.length; i++) {
            RadioButton r = new RadioButton(this);
            r.setId(View.generateViewId());
            r.setText(labels[i]);
            r.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
            r.setPadding(px(4), 0, px(20), 0);
            final String value = values[i];
            g.addView(r);
            if (value.equals(cur)) r.setChecked(true);
            r.setOnCheckedChangeListener((v, on) -> {
                if (on) prefs.edit().putString(key, value).apply();
            });
        }
        parent.addView(g, lp(2));
    }
}
