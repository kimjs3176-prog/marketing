package kr.moa.keyboard;

import android.annotation.SuppressLint;
import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.GridView;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** 이모지 / 클립보드 / 텍스트 편집 패널 (일반 위젯으로 만든다) */
public final class Panels {

    public interface Host {
        void commitText(String s);

        void deleteBackward();

        void backToKeyboard();

        /** android.R.id.selectAll / copy / cut / paste */
        void contextAction(int id);

        /** KeyEvent.KEYCODE_DPAD_* , MOVE_HOME, MOVE_END. select = shift 를 누른 채로 */
        void moveCursor(int keyCode, boolean select);

        List<String> recentEmoji();

        List<String> clips();

        void removeClip(String s);

        void clearClips();

        boolean isPinned(String s);

        /** 📌 고정 ↔ 풀기 */
        void togglePin(String s);
    }

    static final String[] EMOJI_TABS = {"🕘", "😀", "👋", "❤️", "🐶", "🍎", "⚽", "🚗", "💡", "🔣"};

    static final String[][] EMOJI = {
            {}, // 최근 (실행 중에 채움)
            ("😀 😃 😄 😁 😆 😅 🤣 😂 🙂 🙃 😉 😊 😇 🥰 😍 🤩 😘 😗 😚 😙 😋 😛 😜 🤪 😝 🤑 🤗 🤭 🤫 🤔 "
                    + "🤐 🤨 😐 😑 😶 😏 😒 🙄 😬 😌 😔 😪 🤤 😴 😷 🤒 🤕 🤢 🤮 🥵 🥶 🥴 😵 🤯 🤠 🥳 😎 🤓 🧐 😕 "
                    + "😟 🙁 😮 😯 😲 😳 🥺 😦 😧 😨 😰 😥 😢 😭 😱 😖 😣 😞 😓 😩 😫 🥱 😤 😡 😠 🤬 😈 👿 💀 💩 "
                    + "🤡 👻 👽 🤖 😺 😸 😹 😻 😼 😽 🙀 😿 😾").split(" "),
            ("👋 🤚 🖐️ ✋ 🖖 👌 🤌 🤏 ✌️ 🤞 🤟 🤘 🤙 👈 👉 👆 👇 ☝️ 👍 👎 ✊ 👊 🤛 🤜 👏 🙌 👐 🤲 🤝 🙏 "
                    + "✍️ 💅 💪 🦾 👀 👁️ 👅 👄 🧠 👶 🧒 👦 👧 🧑 👱 👨 👩 🧓 👴 👵 🙍 🙎 🙅 🙆 💁 🙋 🙇 🤦 🤷 "
                    + "👮 👷 💂 🕵️ 👩‍⚕️ 👨‍🌾 👩‍🍳 👨‍🎓 👩‍🏫 👨‍💻 👩‍💼 👨‍🔬 🧑‍🚀 👫 👪 💏 💑").split(" "),
            ("❤️ 🧡 💛 💚 💙 💜 🖤 🤍 🤎 💔 ❣️ 💕 💞 💓 💗 💖 💘 💝 💟 ☮️ ✝️ ☯️ ♈ ⭐ 🌟 ✨ ⚡ 🔥 💥 💯 "
                    + "💢 💬 💭 💤 ✅ ☑️ ✔️ ❌ ❎ ➕ ➖ ➗ ❓ ❗ ‼️ ⁉️ ⭕ 🔴 🟠 🟡 🟢 🔵 🟣 ⚫ ⚪ 🔺 🔻 🔶 🔷").split(" "),
            ("🐶 🐱 🐭 🐹 🐰 🦊 🐻 🐼 🐨 🐯 🦁 🐮 🐷 🐸 🐵 🙈 🙉 🙊 🐔 🐧 🐦 🐤 🦆 🦅 🦉 🐺 🐗 🐴 🦄 🐝 "
                    + "🐛 🦋 🐌 🐞 🐜 🐢 🐍 🦎 🐙 🦑 🦐 🦀 🐡 🐠 🐟 🐬 🐳 🐋 🦈 🐊 🐅 🐆 🦓 🦍 🐘 🦒 🐪 🐄 🐑 🐐 "
                    + "🌵 🎄 🌲 🌳 🌴 🌱 🌿 ☘️ 🍀 🍁 🍂 🍃 🌾 🌷 🌹 🥀 🌺 🌸 🌼 🌻 🌞 🌝 🌛 🌈 ☀️ ⛅ ☁️ 🌧️ ⛄ ❄️").split(" "),
            ("🍎 🍐 🍊 🍋 🍌 🍉 🍇 🍓 🫐 🍈 🍒 🍑 🥭 🍍 🥥 🥝 🍅 🍆 🥑 🥦 🥬 🥒 🌶️ 🌽 🥕 🧄 🧅 🥔 🍠 🥐 "
                    + "🍞 🥖 🧀 🥚 🍳 🥞 🧇 🥓 🍗 🍖 🌭 🍔 🍟 🍕 🥪 🌮 🌯 🥗 🍝 🍜 🍲 🍛 🍣 🍱 🥟 🍤 🍙 🍚 🍘 🍥 "
                    + "🍢 🍡 🍧 🍨 🍦 🥧 🧁 🍰 🎂 🍮 🍭 🍬 🍫 🍿 🍩 🍪 🥛 ☕ 🍵 🧃 🥤 🍶 🍺 🍻 🥂 🍷 🍸 🍹").split(" "),
            ("⚽ 🏀 🏈 ⚾ 🥎 🎾 🏐 🏉 🥏 🎱 🏓 🏸 🏒 ⛳ 🏹 🎣 🥊 🥋 ⛸️ 🎿 🏂 🏋️ 🤸 ⛹️ 🏊 🚴 🏆 🥇 🥈 🥉 "
                    + "🏅 🎖️ 🎫 🎪 🎭 🎨 🎬 🎤 🎧 🎼 🎹 🥁 🎷 🎺 🎸 🎻 🎲 ♟️ 🎯 🎳 🎮 🧩 🎁 🎈 🎉 🎊 🎀").split(" "),
            ("🚗 🚕 🚙 🚌 🚎 🏎️ 🚓 🚑 🚒 🚐 🚚 🚛 🚜 🛵 🏍️ 🚲 🛴 🚨 🚔 🚍 🚘 🚖 🚡 🚠 🚟 🚃 🚋 🚞 🚝 🚄 "
                    + "🚅 🚈 🚂 🚆 🚇 🚊 🚉 ✈️ 🛫 🛬 💺 🚀 🛸 🚁 ⛵ 🚤 🛳️ ⛴️ 🚢 ⚓ ⛽ 🚧 🚦 🗺️ 🗽 🗼 🏰 🏯 🏟️ 🎡 "
                    + "🎢 🎠 ⛲ 🏖️ 🏝️ 🏜️ 🌋 ⛰️ 🏔️ 🗻 🏕️ 🏠 🏡 🏢 🏬 🏣 🏥 🏦 🏨 🏪 🏫 🏛️ ⛪ 🕌 🌃 🌆 🌉").split(" "),
            ("💡 🔦 🕯️ 📱 💻 ⌨️ 🖥️ 🖨️ 🖱️ 💽 💾 💿 📷 📹 🎥 📞 ☎️ 📺 📻 ⏰ ⌛ ⏳ 📡 🔋 🔌 💸 💵 💳 💎 ⚖️ "
                    + "🔧 🔨 🛠️ ⛏️ 🔩 ⚙️ 🧱 🔫 💣 🔪 🛡️ 🔮 💈 🔭 🔬 💊 💉 🧬 🧪 🌡️ 🧹 🧺 🧻 🚽 🛁 🔑 🗝️ 🚪 🛋️ 🛏️ "
                    + "🧸 🖼️ 🛍️ 🛒 🎁 ✉️ 📩 📨 📦 📮 📝 📁 📂 📅 📆 📇 📈 📉 📊 📋 📌 📍 📎 📏 📐 ✂️ 🔒 🔓 🖊️ ✏️ 📚 📖 🔖").split(" "),
            ("↖️ ⬆️ ↗️ ➡️ ↘️ ⬇️ ↙️ ⬅️ ↔️ ↕️ 🔄 🔙 🔚 🔛 🔜 🔝 ▶️ ⏸️ ⏹️ ⏺️ ⏭️ ⏮️ ⏩ ⏪ 🔀 🔁 🔂 🔼 🔽 #️⃣ "
                    + "*️⃣ 0️⃣ 1️⃣ 2️⃣ 3️⃣ 4️⃣ 5️⃣ 6️⃣ 7️⃣ 8️⃣ 9️⃣ 🔟 🆗 🆕 🆒 🆓 🆙 🆘 ℹ️ Ⓜ️ 🅰️ 🅱️ 🆎 🅾️ ©️ ®️ ™️ 💲 ♻️ 🚫 "
                    + "⛔ 📵 🔞 ☢️ ☣️ ⚠️ 🚸 🔰 🔱 ⚜️ 🏁 🚩 🎌 🏴 🏳️ 🇰🇷 🇺🇸 🇯🇵 🇨🇳 🇬🇧 🇫🇷 🇩🇪").split(" "),
    };

    private Panels() {
    }

    // ───────────────────────── 공통 스타일 ─────────────────────────

    static int px(Context c, float dp) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, dp, c.getResources().getDisplayMetrics());
    }

    static GradientDrawable round(Context c, int color, float radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(px(c, radiusDp));
        return g;
    }

    static StateListDrawable keyBg(Context c, int normal, int pressed) {
        StateListDrawable s = new StateListDrawable();
        s.addState(new int[]{android.R.attr.state_pressed}, round(c, pressed, 7));
        s.addState(new int[]{}, round(c, normal, 7));
        return s;
    }

    static TextView button(Context c, KbTheme t, String label, boolean func, float textSp) {
        TextView b = new TextView(c);
        b.setText(label);
        b.setGravity(Gravity.CENTER);
        b.setTextColor(t.text);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, textSp);
        b.setBackground(func ? keyBg(c, t.funcKey, t.funcPressed) : keyBg(c, t.key, t.keyPressed));
        b.setClickable(true);
        return b;
    }

    static LinearLayout.LayoutParams weighted(Context c, float weight, int heightPx) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, heightPx, weight);
        int m = px(c, 3);
        lp.setMargins(m, m, m, m);
        return lp;
    }

    /** 누르고 있으면 반복 */
    @SuppressLint("ClickableViewAccessibility")
    static void repeatOnHold(View v, Runnable action) {
        Handler h = new Handler(Looper.getMainLooper());
        Runnable[] loop = new Runnable[1];
        loop[0] = () -> {
            action.run();
            h.postDelayed(loop[0], 60);
        };
        v.setOnTouchListener((view, e) -> {
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    view.setPressed(true);
                    action.run();
                    h.postDelayed(loop[0], 400);
                    return true;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    view.setPressed(false);
                    h.removeCallbacks(loop[0]);
                    return true;
                default:
                    return true;
            }
        });
    }

    // ───────────────────────── 이모지 ─────────────────────────

    static View emoji(Context c, KbTheme t, int height, String backLabel, Host host) {
        LinearLayout root = new LinearLayout(c);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(t.background);
        root.setLayoutParams(new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, height));

        GridView grid = new GridView(c);
        grid.setColumnWidth(px(c, 58));
        grid.setNumColumns(GridView.AUTO_FIT);
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setSelector(round(c, t.keyPressed, 10));
        grid.setVerticalScrollBarEnabled(true);

        EmojiAdapter adapter = new EmojiAdapter(c);
        grid.setAdapter(adapter);
        grid.setOnItemClickListener((parent, view, pos, id) -> host.commitText(adapter.items.get(pos)));

        // 분류 탭
        HorizontalScrollView tabScroll = new HorizontalScrollView(c);
        tabScroll.setHorizontalScrollBarEnabled(false);
        LinearLayout tabs = new LinearLayout(c);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        tabScroll.addView(tabs);
        TextView[] tabViews = new TextView[EMOJI_TABS.length];
        for (int i = 0; i < EMOJI_TABS.length; i++) {
            final int idx = i;
            TextView tab = new TextView(c);
            tab.setText(EMOJI_TABS[i]);
            tab.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
            tab.setGravity(Gravity.CENTER);
            tab.setPadding(px(c, 16), 0, px(c, 16), 0);
            tab.setOnClickListener(v -> {
                selectTab(c, t, tabViews, idx);
                adapter.set(idx == 0 ? host.recentEmoji() : Arrays.asList(EMOJI[idx]));
                grid.setSelection(0);
            });
            tabViews[i] = tab;
            tabs.addView(tab, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, px(c, 42)));
        }
        root.addView(tabScroll, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, px(c, 42)));
        root.addView(grid, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        // 아래 줄: 돌아가기 / 스페이스 / 지우기
        LinearLayout bottom = new LinearLayout(c);
        bottom.setOrientation(LinearLayout.HORIZONTAL);
        int bh = px(c, 48);
        TextView back = button(c, t, backLabel, true, 16);
        back.setOnClickListener(v -> host.backToKeyboard());
        TextView space = button(c, t, "", false, 14);
        space.setOnClickListener(v -> host.commitText(" "));
        TextView del = button(c, t, "⌫", true, 20);
        repeatOnHold(del, host::deleteBackward);
        bottom.addView(back, weighted(c, 1.5f, bh));
        bottom.addView(space, weighted(c, 6f, bh));
        bottom.addView(del, weighted(c, 1.5f, bh));
        bottom.setPadding(px(c, 4), 0, px(c, 4), px(c, 4));
        root.addView(bottom);

        List<String> recent = host.recentEmoji();
        int start = recent.isEmpty() ? 1 : 0;
        selectTab(c, t, tabViews, start);
        adapter.set(start == 0 ? recent : Arrays.asList(EMOJI[start]));
        return root;
    }

    private static void selectTab(Context c, KbTheme t, TextView[] tabs, int sel) {
        for (int i = 0; i < tabs.length; i++) {
            tabs[i].setBackground(i == sel ? round(c, t.keyPressed, 10) : null);
        }
    }

    private static final class EmojiAdapter extends BaseAdapter {
        final Context c;
        List<String> items = new ArrayList<>();

        EmojiAdapter(Context c) {
            this.c = c;
        }

        void set(List<String> list) {
            items = new ArrayList<>(list);
            notifyDataSetChanged();
        }

        @Override
        public int getCount() {
            return items.size();
        }

        @Override
        public Object getItem(int i) {
            return items.get(i);
        }

        @Override
        public long getItemId(int i) {
            return i;
        }

        @Override
        public View getView(int i, View convert, ViewGroup parent) {
            TextView v = convert instanceof TextView ? (TextView) convert : new TextView(c);
            v.setText(items.get(i));
            v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 28);
            v.setGravity(Gravity.CENTER);
            v.setLayoutParams(new GridView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, px(c, 54)));
            return v;
        }
    }

    // ───────────────────────── 클립보드 ─────────────────────────

    static View clipboard(Context c, KbTheme t, int height, Host host) {
        LinearLayout root = new LinearLayout(c);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(t.background);
        root.setLayoutParams(new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, height));
        root.setPadding(px(c, 8), px(c, 4), px(c, 8), px(c, 4));

        LinearLayout head = new LinearLayout(c);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(c);
        title.setText("클립보드  ·  누르면 붙여넣기, 📌 고정, 길게 누르면 삭제");
        title.setTextColor(t.subText);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        head.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView clear = new TextView(c);
        clear.setText("모두 지우기");
        clear.setTextColor(t.accent);
        clear.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        clear.setPadding(px(c, 12), px(c, 8), px(c, 12), px(c, 8));
        head.addView(clear);
        root.addView(head);

        GridView grid = new GridView(c);
        grid.setNumColumns(3);
        grid.setHorizontalSpacing(px(c, 6));
        grid.setVerticalSpacing(px(c, 6));
        grid.setSelector(new android.graphics.drawable.ColorDrawable(0));
        TextView empty = new TextView(c);
        empty.setText("복사한 글이 여기에 모입니다.");
        empty.setTextColor(t.subText);
        empty.setGravity(Gravity.CENTER);
        empty.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);

        BaseAdapter adapter = new BaseAdapter() {
            @Override
            public int getCount() {
                return host.clips().size();
            }

            @Override
            public Object getItem(int i) {
                return host.clips().get(i);
            }

            @Override
            public long getItemId(int i) {
                return i;
            }

            @Override
            public View getView(int i, View convert, ViewGroup parent) {
                String clip = host.clips().get(i);
                boolean pinned = host.isPinned(clip);
                android.widget.FrameLayout cell = new android.widget.FrameLayout(c);
                cell.setBackground(keyBg(c, t.key, t.keyPressed));
                cell.setLayoutParams(new GridView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, px(c, 76)));
                TextView v = new TextView(c);
                v.setText(clip);
                v.setTextColor(t.text);
                v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                v.setMaxLines(3);
                v.setEllipsize(TextUtils.TruncateAt.END);
                v.setPadding(px(c, 12), px(c, 10), px(c, 40), px(c, 10));
                cell.addView(v, new android.widget.FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
                PinView pin = new PinView(c, pinned ? t.accent : t.subText & 0x88FFFFFF, pinned);
                pin.setOnClickListener(x -> {
                    host.togglePin(clip);
                    notifyDataSetChanged();
                });
                android.widget.FrameLayout.LayoutParams plp = new android.widget.FrameLayout.LayoutParams(
                        px(c, 40), px(c, 40), Gravity.TOP | Gravity.END);
                cell.addView(pin, plp);
                return cell;
            }
        };
        grid.setAdapter(adapter);
        grid.setOnItemClickListener((p, v, pos, id) -> host.commitText(host.clips().get(pos)));
        grid.setOnItemLongClickListener((p, v, pos, id) -> {
            host.removeClip(host.clips().get(pos));
            adapter.notifyDataSetChanged();
            empty.setVisibility(host.clips().isEmpty() ? View.VISIBLE : View.GONE);
            return true;
        });
        clear.setOnClickListener(v -> {
            host.clearClips();
            adapter.notifyDataSetChanged();
            empty.setVisibility(View.VISIBLE);
        });

        android.widget.FrameLayout body = new android.widget.FrameLayout(c);
        body.addView(grid);
        body.addView(empty);
        empty.setVisibility(host.clips().isEmpty() ? View.VISIBLE : View.GONE);
        root.addView(body, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        return root;
    }

    // ───────────────────────── 텍스트 편집 ─────────────────────────

    static View editor(Context c, KbTheme t, int height, Host host) {
        LinearLayout root = new LinearLayout(c);
        root.setOrientation(LinearLayout.HORIZONTAL);
        root.setBackgroundColor(t.background);
        root.setLayoutParams(new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, height));
        root.setPadding(px(c, 6), px(c, 6), px(c, 6), px(c, 8));

        boolean[] selecting = {false};

        // 왼쪽: 방향키 + 선택
        LinearLayout arrows = new LinearLayout(c);
        arrows.setOrientation(LinearLayout.VERTICAL);
        LinearLayout a1 = row(c), a2 = row(c), a3 = row(c);
        TextView up = button(c, t, "▲", true, 20);
        TextView left = button(c, t, "◀", true, 20);
        TextView sel = button(c, t, "선택", false, 17);
        TextView right = button(c, t, "▶", true, 20);
        TextView down = button(c, t, "▼", true, 20);
        repeatOnHold(up, () -> host.moveCursor(android.view.KeyEvent.KEYCODE_DPAD_UP, selecting[0]));
        repeatOnHold(left, () -> host.moveCursor(android.view.KeyEvent.KEYCODE_DPAD_LEFT, selecting[0]));
        repeatOnHold(right, () -> host.moveCursor(android.view.KeyEvent.KEYCODE_DPAD_RIGHT, selecting[0]));
        repeatOnHold(down, () -> host.moveCursor(android.view.KeyEvent.KEYCODE_DPAD_DOWN, selecting[0]));
        sel.setOnClickListener(v -> {
            selecting[0] = !selecting[0];
            sel.setBackground(selecting[0] ? keyBg(c, t.accent, t.accent) : keyBg(c, t.key, t.keyPressed));
            sel.setTextColor(selecting[0] ? t.accentText : t.text);
        });
        a1.addView(new View(c), weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a1.addView(up, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a1.addView(new View(c), weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a2.addView(left, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a2.addView(sel, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a2.addView(right, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a3.addView(new View(c), weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a3.addView(down, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        a3.addView(new View(c), weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        arrows.addView(a1, rowLp());
        arrows.addView(a2, rowLp());
        arrows.addView(a3, rowLp());
        root.addView(arrows, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1.1f));

        // 오른쪽: 편집 동작
        LinearLayout acts = new LinearLayout(c);
        acts.setOrientation(LinearLayout.VERTICAL);
        LinearLayout b1 = row(c), b2 = row(c), b3 = row(c);
        TextView all = button(c, t, "전체 선택", true, 16);
        all.setOnClickListener(v -> host.contextAction(android.R.id.selectAll));
        TextView copy = button(c, t, "복사", true, 16);
        copy.setOnClickListener(v -> host.contextAction(android.R.id.copy));
        TextView cut = button(c, t, "잘라내기", true, 16);
        cut.setOnClickListener(v -> host.contextAction(android.R.id.cut));
        TextView paste = button(c, t, "붙여넣기", true, 16);
        paste.setOnClickListener(v -> host.contextAction(android.R.id.paste));
        TextView home = button(c, t, "줄 처음", true, 16);
        home.setOnClickListener(v -> host.moveCursor(android.view.KeyEvent.KEYCODE_MOVE_HOME, selecting[0]));
        TextView end = button(c, t, "줄 끝", true, 16);
        end.setOnClickListener(v -> host.moveCursor(android.view.KeyEvent.KEYCODE_MOVE_END, selecting[0]));
        TextView del = button(c, t, "⌫", true, 20);
        repeatOnHold(del, host::deleteBackward);
        TextView back = button(c, t, "키보드", false, 16);
        back.setTypeface(Typeface.DEFAULT_BOLD);
        back.setOnClickListener(v -> host.backToKeyboard());
        b1.addView(all, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        b1.addView(copy, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        b1.addView(cut, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        b2.addView(paste, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        b2.addView(home, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        b2.addView(end, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        b3.addView(back, weighted(c, 2, ViewGroup.LayoutParams.MATCH_PARENT));
        b3.addView(del, weighted(c, 1, ViewGroup.LayoutParams.MATCH_PARENT));
        acts.addView(b1, rowLp());
        acts.addView(b2, rowLp());
        acts.addView(b3, rowLp());
        root.addView(acts, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1.6f));
        return root;
    }

    /** 클립보드 칸 오른쪽 위의 📌 단추 */
    private static final class PinView extends View {
        final int color;
        final boolean filled;

        PinView(Context c, int color, boolean filled) {
            super(c);
            this.color = color;
            this.filled = filled;
            setClickable(true);
            setContentDescription(filled ? "고정 풀기" : "고정");
        }

        @Override
        protected void onDraw(android.graphics.Canvas cv) {
            float s = getWidth() * 0.45f;
            Icons.draw(cv, Icons.PIN, getWidth() / 2f, getHeight() / 2f, s, color);
            if (filled) {
                android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
                p.setColor(color);
                cv.drawCircle(getWidth() / 2f, getHeight() / 2f - s * 0.15f, s * 0.22f, p);
            }
        }
    }

    private static LinearLayout row(Context c) {
        LinearLayout l = new LinearLayout(c);
        l.setOrientation(LinearLayout.HORIZONTAL);
        return l;
    }

    private static LinearLayout.LayoutParams rowLp() {
        return new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
    }
}
