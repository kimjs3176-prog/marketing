package kr.moa.keyboard;

import java.util.ArrayList;

/**
 * 두벌식 한글 조합기.
 * 자판에서 들어온 호환 자모(ㄱ, ㅏ …)를 받아 음절로 조합한다.
 * 백스페이스는 "자모 단위"로 지운다(각 → 가 → ㄱ).
 */
public final class HangulComposer {

    static final String CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
    static final String JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ";
    static final String JONG = "\0ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";

    /** 겹모음: a+b=c */
    private static final String[] VOWEL_PAIRS = {
            "ㅗㅏㅘ", "ㅗㅐㅙ", "ㅗㅣㅚ", "ㅜㅓㅝ", "ㅜㅔㅞ", "ㅜㅣㅟ", "ㅡㅣㅢ"
    };
    /** 겹받침: a+b=c */
    private static final String[] JONG_PAIRS = {
            "ㄱㅅㄳ", "ㄴㅈㄵ", "ㄴㅎㄶ", "ㄹㄱㄺ", "ㄹㅁㄻ", "ㄹㅂㄼ", "ㄹㅅㄽ",
            "ㄹㅌㄾ", "ㄹㅍㄿ", "ㄹㅎㅀ", "ㅂㅅㅄ"
    };

    /** 단모음: 같은 모음 두 번 → 이중모음 */
    private static final String[] DOUBLE_VOWELS = {
            "ㅏㅏㅑ", "ㅓㅓㅕ", "ㅗㅗㅛ", "ㅜㅜㅠ", "ㅐㅐㅒ", "ㅔㅔㅖ"
    };
    /** 단모음: 같은 자음 두 번 → 된소리 (초성) */
    private static final String[] DOUBLE_CONS = {
            "ㄱㄱㄲ", "ㄷㄷㄸ", "ㅂㅂㅃ", "ㅅㅅㅆ", "ㅈㅈㅉ"
    };
    /** 단모음: 같은 자음 두 번 → 쌍받침 */
    private static final String[] DOUBLE_JONG = {"ㄱㄱㄲ", "ㅅㅅㅆ"};

    /** 단모음 자판 규칙(같은 키 두 번) 사용 */
    private boolean danmoeum;

    public void setDanmoeum(boolean on) {
        danmoeum = on;
    }

    /** 같은 자음 두 번 → 쌍자음 (단모음 자판은 항상 켜짐) */
    private boolean doubleCons;

    public void setDoubleConsonant(boolean on) {
        doubleCons = on;
    }

    private boolean dc() {
        return danmoeum || doubleCons;
    }

    /** 같은 자음 두 번으로 만든 쌍받침 뒤에 모음이 올 때, 어느 쪽으로 나눌지 정해 준다 */
    public interface DoubleSplit {
        /**
         * @param whole 쌍자음을 통째로 넘긴 경우 (예: 느끼)
         * @param split 둘로 나눈 경우 (예: 늑기)
         * @return whole 쪽이 맞으면 true
         */
        boolean keepWhole(String whole, String split);
    }

    private DoubleSplit doubleSplit;

    public void setDoubleSplit(DoubleSplit d) {
        doubleSplit = d;
    }

    /** 지금 받침이 같은 자음 두 번(ㄱ+ㄱ)으로 만들어졌나. ㄲ 을 바로 친 것은 아니다 */
    private boolean jongFromDoubleTap() {
        if (!dc() || stack.size() < 2) return false;
        State s = stack.get(stack.size() - 1), prev = stack.get(stack.size() - 2);
        return prev.cho == s.cho && prev.jung == s.jung && prev.jong != 0
                && combine(DOUBLE_JONG, prev.jong, prev.jong) == s.jong;
    }

    /** 조합 상태 한 단계 (0 = 없음) */
    private static final class State {
        final char cho, jung, jong;

        State(char cho, char jung, char jong) {
            this.cho = cho;
            this.jung = jung;
            this.jong = jong;
        }
    }

    /** 현재 음절을 만들어 온 단계들. 백스페이스는 한 단계씩 되돌린다. */
    private final ArrayList<State> stack = new ArrayList<>();

    public static boolean isJamo(char c) {
        return (c >= 'ㄱ' && c <= 'ㅣ');
    }

    public static boolean isVowel(char c) {
        return JUNG.indexOf(c) >= 0;
    }

    public boolean isComposing() {
        return !stack.isEmpty();
    }

    public void reset() {
        stack.clear();
    }

    /** 지금 조합 상태를 저장 (천지인 자판이 되돌릴 때 씀) */
    public Object save() {
        return new ArrayList<>(stack);
    }

    @SuppressWarnings("unchecked")
    public void restore(Object saved) {
        stack.clear();
        stack.addAll((ArrayList<State>) saved);
    }

    private State top() {
        return stack.isEmpty() ? new State('\0', '\0', '\0') : stack.get(stack.size() - 1);
    }

    /** 지금 조합 중인 글자(없으면 "") */
    public String composing() {
        return render(top());
    }

    /**
     * 자모 하나를 넣는다.
     *
     * @return 이번 입력으로 확정된 글자(없으면 "")
     */
    public String input(char c) {
        State s = top();
        if (!isJamo(c)) {
            String done = render(s);
            stack.clear();
            return done;
        }
        if (isVowel(c)) {
            if (s.cho == 0 && s.jung == 0) {               // 빈 상태
                push(new State('\0', c, '\0'));
                return "";
            }
            if (s.jong == 0) {
                if (s.jung == 0) {                          // 초성만 있음
                    push(new State(s.cho, c, '\0'));
                    return "";
                }
                char v = combine(VOWEL_PAIRS, s.jung, c);   // 겹모음?
                if (v == 0 && danmoeum) v = combine(DOUBLE_VOWELS, s.jung, c);
                if (v != 0) {
                    push(new State(s.cho, v, '\0'));
                    return "";
                }
                String done = render(s);
                stack.clear();
                push(new State('\0', c, '\0'));
                return done;
            }
            // 받침이 있는데 모음이 옴 → 받침(의 뒷부분)을 다음 글자 초성으로 넘긴다
            boolean tapped = jongFromDoubleTap();
            char[] split = splitJong(s.jong, tapped);
            if (tapped && split[0] != 0 && doubleSplit != null) {
                // 학교(ㄱ|ㄱ) 인지 느끼(ㄲ) 인지 사전으로 고른다
                String whole = render(new State(s.cho, s.jung, '\0')) + render(new State(s.jong, c, '\0'));
                String parts = render(new State(s.cho, s.jung, split[0])) + render(new State(split[1], c, '\0'));
                if (doubleSplit.keepWhole(whole, parts)) split = new char[]{'\0', s.jong};
            }
            String done = render(new State(s.cho, s.jung, split[0]));
            stack.clear();
            push(new State(split[1], '\0', '\0'));
            push(new State(split[1], c, '\0'));
            return done;
        }

        // 자음
        if (s.cho == 0 && s.jung == 0) {
            push(new State(c, '\0', '\0'));
            return "";
        }
        if (dc() && s.cho != 0 && s.jung == 0) {
            char d = combine(DOUBLE_CONS, s.cho, c);       // ㄱㄱ → ㄲ
            if (d != 0) {
                push(new State(d, '\0', '\0'));
                return "";
            }
        }
        if (s.cho != 0 && s.jung != 0) {
            if (s.jong == 0) {
                if (JONG.indexOf(c) > 0) {                   // 받침이 될 수 있는 자음
                    push(new State(s.cho, s.jung, c));
                    return "";
                }
            } else {
                char j = combine(JONG_PAIRS, s.jong, c);     // 겹받침?
                if (j == 0 && dc()) j = combine(DOUBLE_JONG, s.jong, c);
                if (j != 0) {
                    push(new State(s.cho, s.jung, j));
                    return "";
                }
            }
        }
        String done = render(s);
        stack.clear();
        push(new State(c, '\0', '\0'));
        return done;
    }

    /** 자모 단위로 한 단계 지운다. 지울 조합 글자가 없으면 false. */
    public boolean backspace() {
        if (stack.isEmpty()) return false;
        stack.remove(stack.size() - 1);
        return true;
    }

    private void push(State s) {
        stack.add(s);
    }

    private static char combine(String[] pairs, char a, char b) {
        for (String p : pairs) {
            if (p.charAt(0) == a && p.charAt(1) == b) return p.charAt(2);
        }
        return 0;
    }

    /** 받침을 [남는 받침, 다음 초성]으로 나눈다 */
    private static char[] splitJong(char jong, boolean danmoeum) {
        for (String p : JONG_PAIRS) {
            if (p.charAt(2) == jong) return new char[]{p.charAt(0), p.charAt(1)};
        }
        if (danmoeum) {   // 같은 자음 두 번으로 만든 쌍받침: 옷 + ㅅ + ㅗ → 옷소
            for (String p : DOUBLE_JONG) {
                if (p.charAt(2) == jong) return new char[]{p.charAt(0), p.charAt(1)};
            }
        }
        return new char[]{'\0', jong};
    }

    /**
     * 받침 X 뒤에 초성 X 를 치고 모음 v 가 올 때(예: 늑 + ㄱ + ㅣ)의 두 가지 읽기.
     * 같은 자음 두 번을 쌍자음으로 친 것일 수 있다(느 + 끼).
     *
     * @return {나눈 것(늑기), 쌍자음(느끼), 받침 뺀 앞 글자(느)}. 해당 없으면 null
     */
    public static String[] doubleReadings(char prev, char cho, char v) {
        if (prev < 0xAC00 || prev > 0xD7A3 || !isVowel(v)) return null;
        int idx = prev - 0xAC00, ji = idx % 28;
        if (ji == 0 || JONG.charAt(ji) != cho) return null;
        char dbl = combine(DOUBLE_CONS, cho, cho);
        if (dbl == 0) return null;
        String bare = String.valueOf((char) (prev - ji));
        String next = render(new State(cho, v, '\0'));
        String dnext = render(new State(dbl, v, '\0'));
        return new String[]{prev + next, bare + dnext, bare};
    }

    private static String render(State s) {
        if (s.cho != 0 && s.jung != 0) {
            int ci = CHO.indexOf(s.cho);
            int vi = JUNG.indexOf(s.jung);
            int ji = s.jong == 0 ? 0 : JONG.indexOf(s.jong);
            return String.valueOf((char) (0xAC00 + (ci * 21 + vi) * 28 + ji));
        }
        if (s.cho != 0) return String.valueOf(s.cho);
        if (s.jung != 0) return String.valueOf(s.jung);
        return "";
    }
}
