package kr.moa.keyboard;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.Reader;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 단어 추천·오타 교정 사전 (안드로이드에 의존하지 않는 순수 자바).
 * <p>
 * 단어를 "누른 키 순서"로 바꿔 비교한다. 한글은 두벌식 자모열(값 → ㄱㅏㅂㅅ), 영어는 소문자.
 * 자판에서 이웃한 키를 잘못 누른 것은 가벼운 오타로 친다(대신 0.6, 쌍자음 ↔ 홑자음 0.3).
 */
public final class Dictionary {

    public static final int UNRANKED = 100000;
    /** 이만큼 써야 사용자가 '아는 단어'로 친다 */
    private static final int KNOWN_COUNT = 2;
    private static final int MAX_USER_WORDS = 3000;
    /** 이보다 드문 영어 단어는 '있는 단어'여도 훨씬 흔한 단어의 오타일 수 있다 */
    private static final int RARE_RANK = 8000;

    public static final class Entry {
        public final String word;
        final String keys;
        int rank = UNRANKED;   // 기본 사전 순위(0 = 가장 흔함)
        boolean phrase;        // 통째로 쓰는 말 목록에 있음(한글 자동 수정 대상)
        public int learned;    // 사용자가 쓴 횟수

        Entry(String word, String keys) {
            this.word = word;
            this.keys = keys;
        }

        boolean usable() {
            return rank != UNRANKED || learned >= KNOWN_COUNT;
        }
    }

    private final Map<String, Entry> enMap = new HashMap<>();
    private final Map<String, Entry> koMap = new HashMap<>();
    private final List<Entry> en = new ArrayList<>();
    private final List<Entry> ko = new ArrayList<>();
    private int userWords;
    private String[] enSorted, koSorted;   // 앞부분 찾기용 (정렬된 키열)
    private boolean sortedDirty = true;

    // ───────────────────────── 불러오기 / 학습 ─────────────────────────

    /** 한 줄에 한 단어, 흔한 순서대로 */
    public synchronized void load(Reader r, boolean korean) throws IOException {
        load(r, korean, false);
    }

    /** @param phrase 문장에서 통째로 쓰는 말 목록 (한글 자동 수정은 이것과 익힌 말로만) */
    public synchronized void load(Reader r, boolean korean, boolean phrase) throws IOException {
        BufferedReader br = new BufferedReader(r);
        String line;
        int rank = (korean ? ko : en).size();
        while ((line = br.readLine()) != null) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            Entry e = entry(line, korean, true);
            if (e == null) continue;
            if (e.rank == UNRANKED) e.rank = rank++;
            sortedDirty = true;
            if (phrase) e.phrase = true;
        }
    }

    public static boolean isKoreanWord(String w) {
        for (int i = 0; i < w.length(); i++) {
            char c = w.charAt(i);
            if ((c >= 0xAC00 && c <= 0xD7A3) || (c >= 'ㄱ' && c <= 'ㅣ')) return true;
        }
        return false;
    }

    /** 사용자가 쓴 단어를 익힌다. 단어로 볼 수 없는 것은 무시 */
    public synchronized void learn(String word, int amount) {
        if (!learnable(word)) return;
        boolean korean = isKoreanWord(word);
        Entry e = (korean ? koMap : enMap).get(mapKey(word, korean));
        if (e == null) {
            if (userWords >= MAX_USER_WORDS) return;
            e = entry(word, korean, true);
            if (e == null) return;
        }
        if (e.learned == 0 && e.rank == UNRANKED) userWords++;
        boolean was = e.usable();
        e.learned += amount;
        if (!was && e.usable()) sortedDirty = true;
    }

    /** 학습 기록을 그대로 넣는다(저장해 둔 것 불러오기) */
    public synchronized void setLearned(String word, int count) {
        if (!learnable(word) || count <= 0) return;
        boolean korean = isKoreanWord(word);
        Entry e = (korean ? koMap : enMap).get(mapKey(word, korean));
        if (e == null) {
            e = entry(word, korean, true);
            if (e == null) return;
        }
        if (e.learned == 0 && e.rank == UNRANKED) userWords++;
        e.learned = count;
        sortedDirty = true;
    }

    public synchronized Map<String, Integer> learnedWords() {
        Map<String, Integer> out = new HashMap<>();
        for (Entry e : en) if (e.learned > 0) out.put(e.word, e.learned);
        for (Entry e : ko) if (e.learned > 0) out.put(e.word, e.learned);
        return out;
    }

    /** 이 키열로 시작하는 흔한 단어(또는 익힌 말)가 있는가 */
    public synchronized boolean hasPrefix(String keys, boolean korean) {
        if (keys.isEmpty()) return true;
        if (sortedDirty) {
            enSorted = sortedKeys(en);
            koSorted = sortedKeys(ko);
            sortedDirty = false;
        }
        String[] arr = korean ? koSorted : enSorted;
        int i = java.util.Arrays.binarySearch(arr, keys);
        if (i >= 0) return true;
        i = -i - 1;
        return i < arr.length && arr[i].startsWith(keys);
    }

    private static String[] sortedKeys(List<Entry> list) {
        List<String> out = new ArrayList<>();
        for (Entry e : list) {
            if (e.rank < 30000 || e.learned >= KNOWN_COUNT) out.add(e.keys);
        }
        String[] a = out.toArray(new String[0]);
        java.util.Arrays.sort(a);
        return a;
    }

    public synchronized void clearLearned() {
        sortedDirty = true;
        clear(en, enMap);
        clear(ko, koMap);
        userWords = 0;
    }

    private static void clear(List<Entry> list, Map<String, Entry> map) {
        for (int i = list.size() - 1; i >= 0; i--) {
            Entry e = list.get(i);
            e.learned = 0;
            if (e.rank == UNRANKED) {
                list.remove(i);
                map.values().remove(e);
            }
        }
    }

    private static boolean learnable(String w) {
        if (w == null || w.length() < 2 || w.length() > 30) return false;
        if (isKoreanWord(w)) {
            for (int i = 0; i < w.length(); i++) {
                char c = w.charAt(i);
                if (c < 0xAC00 || c > 0xD7A3) return false;   // 덜 만든 글자(ㅎ, ㅋㅋ)는 익히지 않음
            }
            return true;
        }
        int letters = 0;
        for (int i = 0; i < w.length(); i++) {
            char c = w.charAt(i);
            if (c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z') letters++;
            else if (c != '\'') return false;
        }
        return letters >= 2;
    }

    private Entry entry(String word, boolean korean, boolean create) {
        Map<String, Entry> map = korean ? koMap : enMap;
        String k = mapKey(word, korean);
        Entry e = map.get(k);
        if (e != null || !create) return e;
        String keys = keysOf(word, korean);
        if (keys.isEmpty()) return null;
        e = new Entry(word, keys);
        map.put(k, e);
        (korean ? ko : en).add(e);
        return e;
    }

    private static String mapKey(String w, boolean korean) {
        return korean ? w : w.toLowerCase(Locale.ROOT);
    }

    // ───────────────────────── 조회 ─────────────────────────

    /** 사전에 있거나 사용자가 자주 쓴 단어인가 */
    public synchronized boolean isKnown(String typed) {
        boolean korean = isKoreanWord(typed);
        Entry e = (korean ? koMap : enMap).get(mapKey(typed, korean));
        if (e == null || !e.usable()) return false;
        // "i" 는 사전의 "I" 와 대소문자가 달라 교정 대상
        return e.word.equals(typed) || e.word.equals(e.word.toLowerCase(Locale.ROOT));
    }

    /** 추천 단어(좋은 순). 입력한 단어 자체는 빼고 돌려준다 */
    public synchronized List<String> suggest(String typed, int max) {
        boolean korean = isKoreanWord(typed);
        String tk = keysOf(typed, korean);
        List<String> out = new ArrayList<>();
        if (tk.isEmpty()) return out;
        float limit = limitFor(tk.length());
        List<Entry> pool = korean ? ko : en;
        List<Entry> best = new ArrayList<>();
        List<Float> scores = new ArrayList<>();
        for (Entry e : pool) {
            if (!e.usable() || e.word.equals(typed)) continue;
            if (sub(tk.charAt(0), e.keys.charAt(0)) >= 1f) continue;   // 첫 키가 멀면 건너뜀(빠르게)
            float[] c = cost(tk, e.keys, limit + 0.4f);
            if (c == null) continue;
            float cost = Math.min(c[0], c[1] + 0.35f);
            if (cost > limit) continue;
            float s = cost * 3f + score(e);
            int pos = 0;
            while (pos < scores.size() && scores.get(pos) <= s) pos++;
            if (pos >= max + 4) continue;
            best.add(pos, e);
            scores.add(pos, s);
        }
        for (Entry e : best) {
            String w = applyCase(e.word, typed, korean);
            if (!w.equals(typed) && !out.contains(w)) out.add(w);
            if (out.size() >= max) break;
        }
        return out;
    }

    /** 자동 교정할 단어. 고칠 것이 없으면 null */
    public synchronized String autocorrect(String typed) {
        if (typed == null || typed.isEmpty()) return null;
        boolean korean = isKoreanWord(typed);
        // 사전에 있어도 드문 영어 단어(teh, recieve 같은 흔한 오타 포함)는 훨씬 흔한 단어와 비교한다
        int typedRank = Integer.MAX_VALUE;
        if (isKnown(typed)) {
            Entry te = (korean ? koMap : enMap).get(mapKey(typed, korean));
            if (korean || te.learned >= KNOWN_COUNT || te.rank < RARE_RANK) return null;
            typedRank = te.rank;
        }
        String tk = keysOf(typed, korean);
        if (tk.isEmpty()) return null;
        // 한글은 이웃 키 한 번(0.6)까지만, 영어는 세 글자 이상일 때 한 번 틀린 것까지
        float limit = korean ? (tk.length() >= 4 ? 0.6f : 0f) : (tk.length() >= 3 ? 1.0f : 0f);
        Entry best = null;
        float bestS = Float.MAX_VALUE;
        for (Entry e : korean ? ko : en) {
            if (!e.usable()) continue;
            if (korean && !e.phrase && e.learned < KNOWN_COUNT) continue;
            if (sub(tk.charAt(0), e.keys.charAt(0)) >= 1f) continue;
            if (typedRank != Integer.MAX_VALUE && e.rank * 8L > typedRank) continue;
            float[] c = cost(tk, e.keys, limit + 0.01f);
            if (c == null || c[0] > limit + 0.001f) continue;
            if (typedRank != Integer.MAX_VALUE && c[0] > 0.8f) continue;
            float s = c[0] * 3f + score(e);
            if (s < bestS) {
                bestS = s;
                best = e;
            }
        }
        if (best == null) return null;
        String w = applyCase(best.word, typed, korean);
        return w.equals(typed) ? null : w;
    }

    private static float limitFor(int n) {
        return n <= 2 ? 0.7f : n <= 4 ? 1.3f : 2.0f;
    }

    private static float score(Entry e) {
        float s = e.rank == UNRANKED ? 4.2f : (float) Math.log10(e.rank + 10) * 0.8f;
        if (e.learned >= KNOWN_COUNT) s -= (float) Math.log(1 + e.learned) * 0.6f;
        return s;
    }

    private static String applyCase(String word, String typed, boolean korean) {
        if (korean || typed.isEmpty()) return word;
        boolean allUpper = typed.length() > 1 && typed.equals(typed.toUpperCase(Locale.ROOT));
        if (allUpper) return word.toUpperCase(Locale.ROOT);
        if (Character.isUpperCase(typed.charAt(0))) {
            return Character.toUpperCase(word.charAt(0)) + word.substring(1);
        }
        return word;
    }

    // ───────────────────────── 키 순서 / 거리 ─────────────────────────

    private static final String CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
    private static final String[] JUNG = {"ㅏ", "ㅐ", "ㅑ", "ㅒ", "ㅓ", "ㅔ", "ㅕ", "ㅖ", "ㅗ", "ㅗㅏ", "ㅗㅐ", "ㅗㅣ",
            "ㅛ", "ㅜ", "ㅜㅓ", "ㅜㅔ", "ㅜㅣ", "ㅠ", "ㅡ", "ㅡㅣ", "ㅣ"};
    private static final String JUNG_CHARS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ";
    private static final String[] JONG = {"", "ㄱ", "ㄲ", "ㄱㅅ", "ㄴ", "ㄴㅈ", "ㄴㅎ", "ㄷ", "ㄹ", "ㄹㄱ", "ㄹㅁ",
            "ㄹㅂ", "ㄹㅅ", "ㄹㅌ", "ㄹㅍ", "ㄹㅎ", "ㅁ", "ㅂ", "ㅂㅅ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"};
    private static final String JONG_CHARS = "\0ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";

    /** 단어 → 누른 키 순서 */
    public static String keysOf(String word, boolean korean) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < word.length(); i++) {
            char c = word.charAt(i);
            if (korean) {
                if (c >= 0xAC00 && c <= 0xD7A3) {
                    int s = c - 0xAC00;
                    sb.append(CHO.charAt(s / (21 * 28)));
                    sb.append(JUNG[(s % (21 * 28)) / 28]);
                    sb.append(JONG[s % 28]);
                } else if (JUNG_CHARS.indexOf(c) >= 0) {
                    sb.append(JUNG[JUNG_CHARS.indexOf(c)]);
                } else if (JONG_CHARS.indexOf(c) > 0 && CHO.indexOf(c) < 0) {
                    sb.append(JONG[JONG_CHARS.indexOf(c)]);   // ㄳ 같은 겹자음 낱자
                } else if (c >= 'ㄱ' && c <= 'ㅎ') {
                    sb.append(c);
                }
            } else {
                char l = Character.toLowerCase(c);
                if (l >= 'a' && l <= 'z') sb.append(l);
            }
        }
        return sb.toString();
    }

    private static final Map<Character, float[]> POS = new HashMap<>();

    static {
        String[] en = {"qwertyuiop", "asdfghjkl", "zxcvbnm"};
        String[] ko = {"ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔ", "ㅁㄴㅇㄹㅎㅗㅓㅏㅣ", "ㅋㅌㅊㅍㅠㅜㅡ"};
        String[] koShift = {"ㅃㅉㄸㄲㅆㅛㅕㅑㅒㅖ", "", ""};
        float[] off = {0f, 0.5f, 1.25f};
        for (int r = 0; r < 3; r++) {
            for (int i = 0; i < en[r].length(); i++) POS.put(en[r].charAt(i), new float[]{off[r] + i, r});
            for (int i = 0; i < ko[r].length(); i++) POS.put(ko[r].charAt(i), new float[]{off[r] + i, r});
            for (int i = 0; i < koShift[r].length(); i++) {
                char c = koShift[r].charAt(i);
                if (!POS.containsKey(c)) POS.put(c, new float[]{off[r] + i, r});
            }
        }
    }

    private static float sub(char a, char b) {
        if (a == b) return 0f;
        float[] pa = POS.get(a), pb = POS.get(b);
        if (pa == null || pb == null) return 1f;
        float dx = pa[0] - pb[0], dy = pa[1] - pb[1];
        float d = (float) Math.sqrt(dx * dx + dy * dy);
        if (d < 0.01f) return 0.3f;        // ㄱ ↔ ㄲ, ㅐ ↔ ㅒ (쉬프트)
        if (d <= 1.3f) return 0.6f;        // 이웃 키
        return 1f;
    }

    /**
     * 입력 키열 t 와 후보 키열 k 의 거리.
     *
     * @return {전체 거리, 후보 앞부분과의 거리(자동 완성용)} — limit 를 넘으면 null
     */
    static float[] cost(String t, String k, float limit) {
        int n = t.length(), m = k.length();
        if (m < n - 2) return null;
        float[][] d = new float[n + 1][m + 1];
        for (int j = 0; j <= m; j++) d[0][j] = j;
        for (int i = 1; i <= n; i++) {
            d[i][0] = i;
            float rowMin = d[i][0];
            char tc = t.charAt(i - 1);
            for (int j = 1; j <= m; j++) {
                float v = Math.min(d[i - 1][j] + 1f, d[i][j - 1] + 1f);
                v = Math.min(v, d[i - 1][j - 1] + sub(tc, k.charAt(j - 1)));
                if (i > 1 && j > 1 && tc == k.charAt(j - 2) && t.charAt(i - 2) == k.charAt(j - 1)) {
                    v = Math.min(v, d[i - 2][j - 2] + 0.8f);   // 두 글자 순서 바뀜
                }
                d[i][j] = v;
                if (v < rowMin) rowMin = v;
            }
            if (rowMin > limit) return null;
        }
        float prefix = Float.MAX_VALUE;
        for (int j = Math.max(1, n - 2); j < m; j++) prefix = Math.min(prefix, d[n][j]);
        return new float[]{d[n][m], prefix};
    }
}
