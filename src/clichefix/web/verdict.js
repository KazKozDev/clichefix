// Plain-language verdict. Same words and the same dev rates as clichefix/verdict.py.
// Binoculars flags at or under 0.71. Pass null when that number is absent.
const BINOCULARS_FLAG_AT = 0.71;
const VERDICT_TAIL = " This is not proof of who wrote it.";
const VERDICT_MIX = " These rates come from our test set, where humans and model texts are about half and half, so on real text with a different mix the error rate will differ.";
const VERDICT_TUNED = " Measured on the texts these scores were tuned on; on new texts expect more mistakes. On the public RAID slice the logistic score was near chance (AUC 0.52), so these error rates hold only for text like ours.";
const VERDICT_THREE = {
  3: ["Strong signs of model text",
    "the hand score, the logistic score and Binoculars all flag it", "0 of 119", "53 of 133",
    "wrong for about 0% of texts here (between 0% and 7%)"],
  2: ["Likely model text", "2 of the 3 flags are up", "0 of 119", "41 of 133",
    "wrong for about 0% of texts here (between 0% and 9%)"],
  1: ["Mixed, look at the highlights", "1 of the 3 flags is up", "15 of 119", "31 of 133",
    "wrong for about 33% of texts here (between 21% and 47%)"],
  0: ["No clear signs", "none of the 3 flags is up", "104 of 119", "8 of 133",
    "wrong for about 7% of texts here (between 4% and 13%)"],
};
const VERDICT_TWO = {
  2: ["Strong signs of model text",
    "the hand score and the logistic score both flag it", "0 of 119", "58 of 133",
    "wrong for about 0% of texts here (between 0% and 6%)"],
  1: ["Mixed, look at the highlights", "one of the two flags is up", "8 of 119", "49 of 133",
    "wrong for about 14% of texts here (between 7% and 25%)"],
  0: ["No clear signs", "neither flag is up", "111 of 119", "26 of 133",
    "wrong for about 19% of texts here (between 13% and 26%)"],
};

function binocularsFlagged(value) {
  return value <= BINOCULARS_FLAG_AT;
}

function verdictText(hand, logistic, binoculars) {
  const row = binoculars === null || binoculars === undefined
    ? VERDICT_TWO[(hand ? 1 : 0) + (logistic ? 1 : 0)]
    : VERDICT_THREE[(hand ? 1 : 0) + (logistic ? 1 : 0) + (binoculars ? 1 : 0)];
  return row[0] + ": " + row[1] + ". On our 252 test texts, " + row[2] + " humans and "
    + row[3] + " model texts land here, " + row[4] + "." + VERDICT_MIX + VERDICT_TUNED + VERDICT_TAIL;
}

if (typeof module !== "undefined") {
  module.exports = { verdictText, binocularsFlagged, BINOCULARS_FLAG_AT };
}
