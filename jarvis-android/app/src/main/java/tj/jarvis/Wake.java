package tj.jarvis;

/** Finds the name "Ҷарвис" in recognised words, also when it was heard a little wrong. */
final class Wake {
    private static final String[] NAMES = {"ҷарвис", "ҷарвиз", "ҷорвис"};

    private Wake() {
    }

    /** What was said after the name ("" for the name alone), or null when nobody called. */
    static String command(String text) {
        String[] words = text.toLowerCase(java.util.Locale.ROOT).replaceAll("[^\\p{L}\\p{N} -]", " ").trim().split("\\s+");
        for (int i = 0; i < words.length && i < 3; i++) { // "Ҷарвис", "эй Ҷарвис", "салом Ҷарвис"
            if (isName(words[i])) return rest(words, i + 1);
            if (i + 1 < words.length && words[i].length() < 5 && words[i + 1].length() < 4 && near(words[i] + words[i + 1], 1)) {
                return rest(words, i + 2);
            }
        }
        return null;
    }

    private static String rest(String[] words, int from) {
        return String.join(" ", java.util.Arrays.copyOfRange(words, from, words.length));
    }

    /** Two wrong letters are allowed only in words like "ҷариз" or "ҷалис": "чорво", "чаро" and "ҷавоз" are other words. */
    static boolean isName(String word) {
        if (word.endsWith("ст")) word = word.substring(0, word.length() - 1);
        return near(word, word.matches("..[рл].*[сз]") ? 2 : 1);
    }

    private static boolean near(String word, int mistakes) {
        word = word.replace("дж", "ҷ");
        if (word.length() < 4 || "ҷчж".indexOf(word.charAt(0)) < 0) return false;
        word = "ҷ" + word.substring(1);
        for (String name : NAMES) if (distance(word, name) <= mistakes) return true;
        return false;
    }

    private static int distance(String a, String b) {
        int[] row = new int[b.length() + 1];
        for (int j = 0; j <= b.length(); j++) row[j] = j;
        for (int i = 1; i <= a.length(); i++) {
            int corner = row[0];
            row[0] = i;
            for (int j = 1; j <= b.length(); j++) {
                int up = row[j];
                row[j] = Math.min(Math.min(row[j], row[j - 1]) + 1, corner + (a.charAt(i - 1) == b.charAt(j - 1) ? 0 : 1));
                corner = up;
            }
        }
        return row[b.length()];
    }
}
