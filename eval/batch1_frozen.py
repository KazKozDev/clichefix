"""Frozen batch 1 record. A slice scores this dict and does not refit.

Confirmation rule from the batch report, applied to one slice. A hand or
logistic score PASSes only when its human flags are at most the shipped human
flags on that slice. On dev that bar was 7/119 main and 2/80 wp, today's
shipped counts. Logistic also needs AUC at least 0.02 above hand-plus-markers.
Logistic flags a text only when its score is strictly above the frozen threshold.
Hand flags use the shipped cuts: fiction 29, every other genre 40.
"""
from __future__ import annotations

import json

MAIN_CAP, WP_CAP, AUC_MARGIN = 7, 2, 0.02
FICTION_KEYS = ("g2:i d", "w:bread", "w:hollow", "g2:the rain", "w:bakery")
PUBLISHED_RULE_WEIGHTS = {
    "stock_frame": 3, "staccato": 1, "scene_opener": 3,
    "rhetorical_colon": 1, "corrective_pivot": 3,
}


CONFIRM_RULE = (
    "PASS when human flags <= shipped human flags on this slice "
    "(dev bar: main <= 7, wp <= 2, today's shipped counts). "
    "Logistic also needs AUC >= hand + 0.02. "
    "Logistic flags when score > the frozen threshold. "
    "Hand cuts: fiction 29, other 40."
)

# Dev decision. --pool-slice scores this record and does not refit.
FROZEN: dict = json.loads("\n".join([  # noqa: FLY002
    "{",
    "  \"complete\": true,",
    "  \"markers\": [",
    "    {",
    "      \"id\": \"slop:could hear\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"could hear\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:face pale\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"face pale\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:figure emerged\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"figure emerged\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:fingers flying across\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"fingers flying across\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:held breath\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"held breath\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:leaned forward\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"leaned forward\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:looked like\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"looked like\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:raised eyebrow\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"raised eyebrow\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:would never\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"would never\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"slop:young woman\",",
    "      \"kind\": \"phrase\",",
    "      \"pattern\": \"young woman\",",
    "      \"category\": \"phrasal\",",
    "      \"weight\": 2,",
    "      \"group\": \"slop\"",
    "    },",
    "    {",
    "      \"id\": \"rule-staccato\",",
    "      \"kind\": \"rule\",",
    "      \"name\": \"staccato\",",
    "      \"pattern\": \">= 8 sentences and >= 0.2 of them have <= 6 words\",",
    "      \"category\": \"structural\",",
    "      \"weight\": 1,",
    "      \"group\": \"rule\"",
    "    },",
    "    {",
    "      \"id\": \"rule-rhetorical_colon\",",
    "      \"kind\": \"rule\",",
    "      \"name\": \"rhetorical_colon\",",
    (
        "      \"pattern\": \"one colon; left 4-18 words; right >= 8 words; both sides a verb; left"
        " is not a label\","
    ),
    "      \"category\": \"structural\",",
    "      \"weight\": 1,",
    "      \"group\": \"rule\"",
    "    },",
    "    {",
    "      \"id\": \"rule-corrective_pivot\",",
    "      \"kind\": \"rule\",",
    "      \"name\": \"corrective_pivot\",",
    (
        "      \"pattern\": \"\\\\bnot\\\\b[^.]{0,40}\\\\bat all but\\\\b|n't really\\\\b[^.]{0,40}"
        "\\\\bjust\\\\b|\\\\bdidn't\\\\b[^.]{0,50},\\\\s*just\\\\b\","
    ),
    "      \"category\": \"phrasal\",",
    "      \"weight\": 3,",
    "      \"group\": \"rule\"",
    "    },",
    "    {",
    "      \"id\": \"g2:i d\",",
    "      \"kind\": \"fiction\",",
    "      \"pattern\": \"i d\",",
    "      \"category\": \"fiction\",",
    "      \"weight\": 2,",
    "      \"group\": \"fiction\"",
    "    },",
    "    {",
    "      \"id\": \"w:bread\",",
    "      \"kind\": \"fiction\",",
    "      \"pattern\": \"bread\",",
    "      \"category\": \"fiction\",",
    "      \"weight\": 2,",
    "      \"group\": \"fiction\"",
    "    },",
    "    {",
    "      \"id\": \"w:hollow\",",
    "      \"kind\": \"fiction\",",
    "      \"pattern\": \"hollow\",",
    "      \"category\": \"fiction\",",
    "      \"weight\": 2,",
    "      \"group\": \"fiction\"",
    "    },",
    "    {",
    "      \"id\": \"g2:the rain\",",
    "      \"kind\": \"fiction\",",
    "      \"pattern\": \"the rain\",",
    "      \"category\": \"fiction\",",
    "      \"weight\": 2,",
    "      \"group\": \"fiction\"",
    "    },",
    "    {",
    "      \"id\": \"w:bakery\",",
    "      \"kind\": \"fiction\",",
    "      \"pattern\": \"bakery\",",
    "      \"category\": \"fiction\",",
    "      \"weight\": 2,",
    "      \"group\": \"fiction\"",
    "    }",
    "  ],",
    "  \"dropped\": [",
    "    \"rule3\",",
    "    \"slop:first time\",",
    "    \"rule-scene_opener\",",
    "    \"rule-stock_frame\"",
    "  ],",
    "  \"scoring\": \"logistic\",",
    "  \"wiki\": [],",
    "  \"binoculars\": {",
    "    \"changes_score\": false,",
    "    \"show\": true,",
    "    \"auc\": 0.9316989953876287,",
    "    \"observer\": \"Qwen/Qwen3.5-4B-Base\",",
    "    \"performer\": \"Qwen/Qwen3.5-0.8B-Base\"",
    "  },",
    "  \"cuts\": {",
    "    \"threshold\": 3.039639573142114",
    "  },",
    "  \"coefficients\": {",
    "    \"intercept\": -1.8835126206324344,",
    "    \"weights\": {",
    "      \"category/fiction\": 0.09796109221729839,",
    "      \"category/format\": 0.046269306969189655,",
    "      \"category/human\": 0.4900953064857439,",
    "      \"category/lexical\": 0.060417657797847545,",
    "      \"category/phrasal\": -0.3462214600063446,",
    "      \"category/structural\": 0.14124826402183718,",
    "      \"category/tonal\": 0.2350844065817357,",
    "      \"det-question-then-answer\": 2.036631897018775,",
    "      \"div-rich-vocabulary\": 0.46288698044587356,",
    "      \"g2:i d\": -0.15057215557767645,",
    "      \"g2:the rain\": 0.5211600637245557,",
    "      \"hum-plain-constructions\": 0.4900953064857439,",
    "      \"rep-phrases\": -0.7662786017752751,",
    "      \"rhy-paragraph-length\": 0.5289369268641465,",
    "      \"rhy-sentence-length\": -0.6722386693465049,",
    "      \"rule-corrective_pivot\": 1.3853169965743148,",
    "      \"rule-rhetorical_colon\": -0.664476227040571,",
    "      \"rule-staccato\": 0.37952477262280365,",
    "      \"slop:could hear\": 1.4877148185425135,",
    "      \"slop:face pale\": 0.2478635473465429,",
    "      \"slop:figure emerged\": 2.0740122500374216,",
    "      \"slop:fingers flying across\": 1.633671414225097,",
    "      \"slop:held breath\": 1.9319354082639235,",
    "      \"slop:leaned forward\": 1.444975105806507,",
    "      \"slop:looked like\": 0.406221347095608,",
    "      \"slop:raised eyebrow\": 0.6140527420235241,",
    "      \"slop:would never\": 0.39534249912924746,",
    "      \"slop:young woman\": 2.0773649690717835,",
    "      \"spe-low-concreteness\": -0.11465326584145985,",
    "      \"str-punchline-paragraphs\": 0.4068113655495145,",
    "      \"str-triads\": -0.09123527780828819,",
    "      \"syn-participial-clauses\": -0.22086690628584815,",
    "      \"tec-em-dash-density\": 0.010929416978490808,",
    "      \"tec-mixed-quotes\": 0.09774381048257261,",
    "      \"w:bakery\": 0.11727062064972166,",
    "      \"w:bread\": 0.15709958506827335,",
    "      \"w:hollow\": 0.3120969223124908",
    "    }",
    "  }",
    "}",
]))


def frozen_complete(frozen: dict) -> bool:
    """True when the record can score a slice without choosing weights again."""
    from batch1_markers import marker_ok
    if not isinstance(frozen, dict) or frozen.get("complete") is not True:
        return False
    scoring = frozen.get("scoring")
    cuts = frozen.get("cuts")
    if scoring not in ("hand", "logistic") or not isinstance(cuts, dict):
        return False
    if scoring == "hand":
        if cuts.get("fiction") != 29 or cuts.get("other") != 40:
            return False
    else:
        threshold = cuts.get("threshold")
        coef = frozen.get("coefficients")
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            return False
        if not isinstance(coef, dict) or not isinstance(coef.get("weights"), dict):
            return False
        if not isinstance(coef.get("intercept"), (int, float)):
            return False
    binoculars = frozen.get("binoculars")
    if not isinstance(binoculars, dict) or binoculars.get("changes_score") is not False:
        return False
    markers = frozen.get("markers")
    wiki = frozen.get("wiki")
    if not isinstance(markers, list) or not markers or not isinstance(wiki, list):
        return False
    return all(marker_ok(marker) for marker in [*markers, *wiki])
