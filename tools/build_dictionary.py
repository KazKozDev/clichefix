"""Generate src/clichefix/data/families.yaml and markers/*.yaml (run once; YAML is then the source)."""
import re
import sys
from pathlib import Path

import yaml

OUT = Path(sys.argv[1])
ADDED = "2026-12-10"

# ---------------------------------------------------------------- families
FAMILIES = {
    # lexical
    "ai-vocab-verbs": "Verb from the LLM vocabulary: used far more than in human writing.",
    "ai-vocab-nouns": "Noun from the LLM vocabulary: abstract metaphor instead of specifics.",
    "ai-vocab-adjectives": "Adjective from the LLM vocabulary: inflated or empty evaluation.",
    "ai-vocab-adverbs": "Adverb or connector from the LLM vocabulary; weak alone, density matters.",
    # phrasal
    "chat-openers": "Automatic agreement before the answer; almost never human.",
    "empty-openers": "Empty opener that says nothing.",
    "signposting": "Stock signposting before a plain fact.",
    "faux-casual": "Faux-casual voice: imitation of a human tone that became a template.",
    "inflated-significance": "Inflated significance and legacy: a leading content tell.",
    "superficial-analysis": "Superficial analysis: trailing participle phrase instead of a point.",
    "vague-connection": "Vague 'connection' wording instead of a direct statement.",
    "vague-attribution": "Vague appeal to authority with no concrete source.",
    "challenges-formula": "Formulaic 'challenges and outlook' pattern.",
    "notability-emphasis": "Emphasis on media mentions and online presence instead of facts.",
    "negative-parallelism": "Negative parallelism ('not X but Y'). Weaker than assumed (~3x).",
    "drama-devices": "Artificial drama: question-answer and punchy one-liners.",
    "closing-summary": "Obligatory closing summary.",
    "chat-leftovers": "Chat leftover pasted into the text.",
    "sycophancy": "Flattery and praise of the question; a product of preference tuning.",
    "audience-sweep": "Attempt to address the whole audience at once.",
    "scripted-empathy": "Scripted empathy.",
    "motivational": "Default motivational sign-off.",
    "source-availability-hedge": "Source-availability disclaimer; a leading 2026 tell (Wikipedia).",
    "didactic-caveat": "Didactic caveat or 'consult a professional' advice.",
    "marketing-cliche": "Marketing cliché from press-release writing.",
    "promotional-style": "Promotional and travel-guide style (typical of earlier models).",
    "pangram-phrases": "Phrase from Pangram's list of frequent AI phrases (vendor data, no counts).",
    "copula-avoidance": "Avoidance of plain 'is/has': 'serves as', 'boasts', 'features'.",
    "non-commitment": "Refusal to take a position: 'it depends on your needs'.",
    "hype": "Inflated hype and promises of revolution.",
    # structural
    "structural-blocks": "Stock block or section that models add by default.",
    # format
    "markdown": "Markdown leftovers; fine in a .md file, suspicious in an email or post.",
    "emoji-symbols": "Specific symbols AI uses more than people (not emoji in general).",
    "typography": "Typographic tells: em dash, curly quotes. Depend on model and date.",
    "technical-traces": "Technical trace of copying out of a chat UI.",
    "placeholders": "Unfilled template placeholder.",
    # fiction
    "fiction-cliches": "Stock line of LLM fiction (from memory, not measured).",
    "fiction-names": "Default character name; not corpus-verified.",
    "fiction-imagery": "Stock sensory detail.",
}

# ---------------------------------------------------------------- helpers
PREFIX = {"lexical": "lex", "phrasal": "phr", "structural": "str", "format": "fmt",
          "tonal": "ton", "fiction": "fic"}
store: dict[str, list[dict]] = {c: [] for c in PREFIX}
used_ids: set[str] = set()


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40].rstrip("-") or "x"


def add(cat, family, kind, pattern, weight, ev, example=None, era=None, sugg=None,
        en=None, mid=None):
    assert family in FAMILIES, family
    base = f"{PREFIX[cat]}-{mid or slug(pattern)}"
    mid_ = base
    n = 2
    while mid_ in used_ids:
        mid_ = f"{base}-{n}"
        n += 1
    used_ids.add(mid_)
    m = {"id": mid_, "family": family, "kind": kind, "pattern": pattern, "weight": weight,
         "evidence": ev}
    if era:
        m["era"] = era.split(",")
    if example:
        m["example"] = example
    if sugg:
        m["suggestion"] = sugg
    if en:
        m["explanation_en"] = en
    m["added"] = ADDED
    store[cat].append(m)


def words(cat, family, items):
    """items: 'word:weight:evidence[:era1,era2][=suggestion]'"""
    for it in items:
        sugg = None
        if "=" in it:
            it, sugg = it.split("=", 1)
        parts = it.split(":")
        w, wt, ev = parts[0], int(parts[1]), parts[2]
        era = parts[3] if len(parts) > 3 else None
        add(cat, family, "word", w, wt, ev, era=era, sugg=sugg)


def rx(cat, family, pattern, weight, ev, example, era=None, sugg=None, en=None, mid=None):
    add(cat, family, "regex", pattern, weight, ev, example, era, sugg, en, mid)


def ph(cat, family, pattern, weight, ev, example=None, era=None, sugg=None, mid=None):
    add(cat, family, "phrase", pattern, weight, ev, example or pattern, era, sugg, mid=mid)


# ================================================================ LEXICAL
# Words judged too common to be useful on their own are deliberately left out:
# within, across, particularly, potential, findings, insights, exhibited, key, challenge,
# steady, practical, matters (see docs/dictionary-notes.md).
words("lexical", "ai-vocab-verbs", [
    "delve:3:A:gpt4=look at", "underscore:3:A:gpt4,gpt4o=show", "showcase:2:A:gpt4o,gpt5=show",
    "foster:2:C:gpt4o,gpt6=encourage", "bolster:2:C:gpt4,gpt4o=strengthen",
    "emphasize:1:C:gpt4,gpt4o,gpt5", "enhance:1:C:gpt4o,gpt5=improve",
    "garner:2:C:gpt4=get", "boast:2:C:gpt4=have", "leverage:2:D=use", "harness:2:D=use",
    "navigate:1:D", "embark:2:D=begin", "unlock:2:D", "unleash:2:D", "elevate:2:D=improve",
    "streamline:2:D=simplify", "empower:2:D", "resonate:1:D", "revolutionize:2:B",
    "unravel:2:B", "intertwine:2:B", "weave:1:B", "grapple:2:D",
    "prioritize:2:C:gpt6",
])
rx("lexical", "ai-vocab-verbs", r"\balign(?:s|ed|ing)? with\b", 2, "C", "aligns with your goals",
   era="gpt4o", sugg="fits", mid="align-with")
rx("lexical", "ai-vocab-verbs", r"\bshed(?:s|ding)? light on\b", 2, "B", "shed light on the issue",
   sugg="explain", mid="shed-light-on")
rx("lexical", "ai-vocab-verbs", r"\bpav(?:e|es|ed|ing) the way\b", 2, "B", "paving the way for",
   mid="pave-the-way")
words("lexical", "ai-vocab-nouns", [
    "tapestry:4:A:gpt4", "testament:3:C:gpt4", "realm:2:B", "landscape:1:C:gpt4",
    "journey:1:B", "interplay:2:C:gpt4", "intricacy:2:C:gpt4", "symphony:2:B", "beacon:2:D",
    "labyrinth:2:D", "synergy:2:D", "paradigm:1:D", "myriad:2:D=many",
    "plethora:2:D=many", "camaraderie:2:A", "transcendence:2:B", "nuance:1:B",
])
ph("lexical", "ai-vocab-nouns", "game-changer", 2, "D")
ph("lexical", "ai-vocab-nouns", "deep dive", 2, "C", mid="deep-dive")
words("lexical", "ai-vocab-adjectives", [
    "pivotal:2:A:gpt4,gpt4o=important", "crucial:1:A:gpt4,gpt4o", "vital:1:D", "paramount:2:D",
    "intricate:3:A:gpt4", "nuanced:1:B", "multifaceted:2:C:gpt6", "comprehensive:1:A",
    "robust:1:C", "seamless:2:B", "vibrant:2:C:gpt4,gpt4o", "bustling:1:D",
    "meticulous:3:A:gpt4=careful", "enduring:1:C:gpt4,gpt4o", "valuable:1:C:gpt4",
    "innovative:1:B", "invaluable:2:B", "whimsical:2:B", "transformative:2:D", "profound:2:D",
    "unparalleled:2:D", "groundbreaking:2:C", "captivating:2:D", "enchanting:2:D",
    "commendable:2:D", "noteworthy:1:D", "intriguing:1:D", "renowned:1:C", "palpable:2:A",
    "unspoken:1:D", "dependable:1:C:gpt6", "universally:1:C:gpt6",
])
ph("lexical", "ai-vocab-adjectives", "cutting-edge", 2, "D")
ph("lexical", "ai-vocab-adjectives", "ever-evolving", 2, "D")
ph("lexical", "ai-vocab-adjectives", "ever-changing", 1, "D")
ph("lexical", "ai-vocab-adjectives", "fast-paced", 1, "D")
words("lexical", "ai-vocab-adverbs", [
    "notably:1:A", "moreover:1:B", "furthermore:1:D", "importantly:1:D", "crucially:1:D",
    "ultimately:1:D", "essentially:1:D", "fundamentally:1:D", "effortlessly:1:D",
    "arguably:1:D", "tirelessly:2:B", "vividly:1:B",
])
rx("lexical", "ai-vocab-adverbs", r"(?:(?<=[.!?] )|^)additionally\b", 1, "A",
   "It works. Additionally, it scales.", era="gpt4", mid="additionally-initial")

# ================================================================ PHRASAL
P = "phrasal"
rx(P, "chat-openers", r"^[ \t]*(?:certainly|sure|absolutely|of course)!\s+here(?:'s| is)", 5, "B",
   "Certainly! Here's a summary.", mid="certainly-heres",
   en="Automatic agreement before the answer; Pangram rate 70x.")
rx(P, "chat-openers", r"\bhere(?:'s| is) what you need to know\b", 3, "B",
   "Here's what you need to know.", mid="heres-what-you-need")
rx(P, "chat-openers", r"\bhere(?:'s| is) a (?:quick )?(?:breakdown|overview|summary|guide)\b", 2, "D",
   "Here's a breakdown of the options.", mid="heres-a-breakdown")
rx(P, "chat-openers", r"\bi(?:'d| would) be happy to\b", 1, "B",
   "I'd be happy to help.", mid="happy-to")
rx(P, "empty-openers", r"\bin today(?:'s| s) (?:fast-paced|digital|modern|ever-changing)\b", 4, "B",
   "In today's fast-paced world, ...", mid="todays-fast-paced")
rx(P, "empty-openers", r"\bin the ever-evolving (?:landscape|world|realm) of\b", 4, "B",
   "In the ever-evolving landscape of marketing", mid="ever-evolving-landscape")
rx(P, "empty-openers", r"\bin (?:an|the) ever-(?:evolving|changing) world\b", 3, "D",
   "in an ever-evolving world", mid="in-an-ever-evolving-world")
rx(P, "empty-openers", r"\bin the realm of\b", 2, "D", "in the realm of marketing", mid="in-the-realm-of")
rx(P, "empty-openers", r"\bwhen it comes to\b", 1, "D", "When it comes to coffee,", mid="when-it-comes-to")
rx(P, "empty-openers", r"\bhave you ever wondered\b", 2, "D", "Have you ever wondered why?", mid="ever-wondered")
rx(P, "empty-openers", r"\bimagine a world where\b", 2, "D", "Imagine a world where", mid="imagine-a-world")
rx(P, "empty-openers", r"\blet(?:'s| us) (?:dive in|dive into|unpack|break (?:it|this) down|explore)\b", 2, "D",
   "Let's dive in!", mid="lets-dive-in")
rx(P, "signposting", r"\bit(?:'s| is) (?:important|crucial|worth|essential) (?:to )?(?:note|noting|mention|mentioning|remember)\b",
   3, "B", "It's important to note that", sugg="(delete)", mid="important-to-note",
   en="Stock emphasis before a fact; Pangram: 'it's crucial to note that' 22x.")
rx(P, "signposting", r"\bthis is where [^.]{1,30} comes? in\b", 2, "D",
   "This is where AI comes in.", mid="this-is-where")
rx(P, "signposting", r"\b(?:that being said|with that in mind|that said),", 1, "D",
   "That being said, it works.", mid="that-being-said")
rx(P, "signposting", r"\bthe (?:short|long) answer is\b", 2, "D", "The short answer is yes.",
   mid="short-answer")
rx(P, "signposting", r"\bthink of it (?:as|like)\b", 1, "D", "Think of it as a toolbox.", mid="think-of-it-as")
rx(P, "signposting", r"\b(?:in other words|simply put|in essence),", 1, "D", "Simply put, it works.",
   mid="simply-put")
rx(P, "faux-casual", r"\bhere(?:'s| is) the (?:thing|kicker|deal)\b", 2, "D", "Here's the thing:",
   mid="heres-the-thing")
rx(P, "faux-casual", r"\b(?:okay,? )?real talk\b|\bno fluff\b", 2, "D", "Okay, real talk:",
   mid="real-talk")
rx(P, "faux-casual", r"(?:^|[.!?]\s)honestly\?", 2, "D", "Honestly? It works.", mid="honestly-q")
# inflated significance (Wikipedia, C)
rx(P, "inflated-significance", r"\b(?:stands?|serves?|remains?) as (?:a|an) (?:testament|reminder|symbol)\b", 4, "C",
   "stands as a testament to human resilience", mid="stands-as-testament")
rx(P, "inflated-significance", r"\bis (?:a )?(?:testament|reminder) (?:to|of|that)\b", 3, "C",
   "is a testament to their skill", mid="is-a-testament")
rx(P, "inflated-significance", r"\bplays? (?:a|an) (?:crucial|pivotal|vital|significant|key|important) role\b", 3, "C",
   "plays a pivotal role", sugg="matters", mid="plays-a-role")
rx(P, "inflated-significance", r"\bunderscor(?:es|ing|ed) (?:its|the|their) (?:importance|significance)\b", 4, "C",
   "underscores the importance of", mid="underscores-importance")
rx(P, "inflated-significance", r"\bhighlight(?:s|ing|ed) (?:its|the|their) (?:importance|significance)\b", 3, "C",
   "highlights its significance", mid="highlights-importance")
rx(P, "inflated-significance", r"\breflect(?:s|ing) (?:the )?broader\b", 3, "C",
   "reflects broader trends", mid="reflects-broader")
rx(P, "inflated-significance", r"\bsetting the stage for\b", 2, "C", "setting the stage for change",
   mid="setting-the-stage")
rx(P, "inflated-significance", r"\b(?:key|major|significant) turning point\b|\bmarks? a (?:shift|turning point)\b", 3, "C",
   "marks a shift in how we work", mid="turning-point")
rx(P, "inflated-significance", r"\bindelible mark\b|\bdeeply rooted\b|\bfocal point\b", 2, "C",
   "left an indelible mark", mid="indelible-mark")
rx(P, "inflated-significance", r"\bevolving landscape\b", 3, "C", "the evolving landscape of AI",
   mid="evolving-landscape")
rx(P, "inflated-significance", r"\b(?:lasting|enduring) (?:impact|legacy)\b", 2, "C", "a lasting impact",
   mid="lasting-impact")
rx(P, "inflated-significance", r"\bhas shaped (?:conversations|discussions|debates?) (?:about|around)\b", 3, "C",
   "has shaped conversations about", mid="shaped-conversations")
rx(P, "superficial-analysis",
   r",\s+(?:highlighting|underscoring|emphasizing|ensuring|reflecting|symbolizing|contributing to|"
   r"cultivating|fostering|encompassing|enhancing|showcasing)\b", 2, "C",
   "It grew fast, highlighting its appeal.", mid="trailing-participle",
   en="Trailing participle clause instead of a conclusion; a common sign of shallow analysis.")
rx(P, "superficial-analysis", r"\bvaluable insights?\b", 2, "C", "valuable insights", mid="valuable-insights")
rx(P, "vague-connection", r"\b(?:in connection with|in association with|connected (?:with|to))\b", 1, "C",
   "in connection with the project", mid="in-connection-with")
rx(P, "vague-attribution", r"\b(?:industry reports?|observers have (?:cited|noted)|experts (?:argue|say|believe)|"
   r"some critics argue|many experts)\b", 2, "C", "Experts argue that", mid="experts-argue")
rx(P, "vague-attribution", r"\bstudies (?:show|suggest|have shown)\b", 1, "D", "Studies show that",
   mid="studies-show")
rx(P, "challenges-formula", r"\bdespite (?:its|these|the|their) [^.]{0,40}?challenges\b", 3, "C",
   "Despite these challenges, it grew.", mid="despite-challenges")
rx(P, "challenges-formula", r"\bfaces? (?:several|a number of|many) challenges\b", 2, "C",
   "faces several challenges", mid="faces-challenges")
rx(P, "notability-emphasis", r"\b(?:independent|national|regional|local) (?:coverage|media outlets?)\b", 2, "C",
   "independent coverage", mid="independent-coverage")
rx(P, "notability-emphasis", r"\bmaintains? an? (?:active|strong) (?:digital|social media|online) presence\b", 3, "C",
   "maintains an active social media presence", mid="online-presence")
rx(P, "notability-emphasis", r"\b(?:databases|records|listings|filings) (?:identify|list|describe)\b", 2, "C",
   "Records identify him as", mid="records-identify")
rx(P, "negative-parallelism", r"\b(?:it(?:'s| is)|this is|that(?:'s| is)) not just\b[^.]{3,80}?,?\s+(?:but|it(?:'s| is))",
   2, "B", "It's not just a tool, it's a mindset.", mid="not-just-x-its-y")
rx(P, "negative-parallelism", r"\bnot only\b[^.]{3,80}?\bbut (?:also)?\b", 2, "B",
   "not only fast but also reliable", mid="not-only-but-also")
rx(P, "negative-parallelism", r"\b(?:this|it) (?:isn't|is not|wasn't) (?:just )?about\b[^.]{3,60}\.\s+(?:it(?:'s| is)|it was) about\b",
   2, "B", "This isn't about speed. It's about trust.", mid="isnt-about-its-about")
rx(P, "drama-devices", r"\bthe (?:result|best part|catch|kicker|truth)\?", 2, "D", "The result? Chaos.",
   mid="the-result-q")
rx(P, "drama-devices", r"\blet that sink in\b|\band that(?:'s| is) the point\b", 2, "D", "Let that sink in.",
   mid="let-that-sink-in")
rx(P, "closing-summary", r"(?:^|[.!?]\s+)(?:in conclusion|in summary|to sum up|to summarize|all in all),", 2, "C",
   "In conclusion, it works.", mid="in-conclusion",
   en="Obligatory closing summary; an older tell, still seen in cheaper models.")
rx(P, "closing-summary", r"(?:^|\n)[ \t]*overall,", 1, "D", "Overall, it works.", mid="overall")
rx(P, "closing-summary", r"\bat the end of the day\b", 1, "D", "At the end of the day, it works.",
   mid="end-of-day")
rx(P, "non-commitment", r"\b(?:the choice|it|this) (?:ultimately )?depends on your (?:specific )?(?:needs|goals|situation)\b",
   2, "D", "It depends on your specific needs.", mid="depends-on-needs")
rx(P, "non-commitment", r"\bboth (?:approaches|options|sides) have their (?:merits|pros and cons)\b", 2, "D",
   "Both approaches have their merits.", mid="both-have-merits")
rx(P, "chat-leftovers", r"\bi hope this helps\b", 4, "C", "I hope this helps!", sugg="(delete)", mid="hope-this-helps")
rx(P, "chat-leftovers", r"\blet me know if you(?:'d| would)? (?:like|need|want|have)\b", 3, "C",
   "Let me know if you'd like more detail.", sugg="(delete)", mid="let-me-know")
rx(P, "chat-leftovers", r"\bwould you like me to\b", 3, "C", "Would you like me to expand?",
   sugg="(delete)", mid="would-you-like-me")
rx(P, "chat-leftovers", r"\bfeel free to (?:ask|reach out)\b|\bis there anything else\b", 2, "C",
   "Feel free to ask more.", sugg="(delete)", mid="feel-free")
rx(P, "chat-leftovers", r"\b(?:happy (?:coding|writing)|good luck on your journey)!", 2, "D",
   "Happy coding!", mid="happy-coding")
rx(P, "chat-leftovers", r"\bas an ai(?: language model)?\b|\bas a large language model\b", 5, "C",
   "As an AI language model, I", mid="as-an-ai")
rx(P, "chat-leftovers", r"\bas of my (?:last )?(?:knowledge|training)(?: update| cutoff| data)?\b|\bup to my last training update\b",
   5, "C", "As of my last knowledge update", mid="knowledge-cutoff")
rx(P, "chat-leftovers", r"\bi (?:don't|do not) have (?:personal )?(?:opinions|feelings|experiences)\b", 3, "D",
   "I don't have personal opinions", mid="no-personal-opinions")
rx(P, "chat-leftovers", r"\bi(?:'m| am) sorry, but i (?:can(?:'t|not)|am unable)\b", 3, "D",
   "I'm sorry, but I can't assist with that.", mid="sorry-cant")
rx(P, "chat-leftovers", r"\b(?:my apologies for the confusion|apologies for the (?:oversight|confusion))", 3, "D",
   "My apologies for the confusion.", mid="apologies")
rx(P, "chat-leftovers", r"\byou(?:'re| are) absolutely right\b", 3, "C", "You're absolutely right!",
   mid="absolutely-right")
rx(P, "sycophancy", r"\b(?:great|excellent|fascinating|thoughtful|fantastic) question\b", 4, "C",
   "Great question!", sugg="(delete)", mid="great-question")
rx(P, "sycophancy", r"\bwhat an? (?:fascinating|thoughtful|great|interesting) (?:question|idea|point)\b", 3, "C",
   "What a fascinating question!", mid="what-a-fascinating")
rx(P, "sycophancy", r"\bthat(?:'s| is) a (?:great|excellent|commendable|fantastic) (?:point|goal|idea)\b", 3, "D",
   "That's a great point!", mid="thats-a-great-point")
rx(P, "audience-sweep", r"\bwhether you(?:'re| are) an? [a-z ]{3,25} or an? [a-z ]{3,25}", 2, "D",
   "whether you're a beginner or a seasoned pro", mid="whether-youre-a")
rx(P, "scripted-empathy", r"\bi understand how (?:frustrating|difficult|hard|stressful)\b|\bit(?:'s| is) completely normal to feel\b",
   2, "D", "I understand how frustrating this must be.", mid="scripted-empathy")
rx(P, "motivational", r"\byou(?:'ve| have) got this\b|\bevery step forward counts\b|\byou(?:'re| are) not alone\b", 2, "D",
   "You've got this!", mid="youve-got-this")
rx(P, "source-availability-hedge",
   r"\bnot (?:widely|extensively) (?:available|documented|disclosed|publicly available)\b|"
   r"\b(?:limited|scarce) in the (?:provided|available)\b|\bin the provided (?:sources|search results)\b|"
   r"\bbased on (?:the )?available information\b|\bwhile specific details are (?:limited|scarce|not available)\b",
   3, "C", "Details are not widely documented.", era="gpt5,gpt6", mid="not-widely-documented",
   en="Hedge about source availability; a leading sign of 2026 (Wikipedia).")
rx(P, "source-availability-hedge", r"\bdoes not (?:by itself )?establish\b|\bshould not be confused with\b", 3, "C",
   "does not by itself establish", era="gpt6", mid="does-not-establish")
rx(P, "source-availability-hedge", r"\bshould be (?:treated|presented|regarded) as [^.]{3,60}? rather than\b", 3, "C",
   "should be treated as speculative rather than verified", era="gpt6", mid="treated-as-rather-than")
rx(P, "didactic-caveat", r"\bit is crucial to differentiate\b|\balways consult (?:a|with a) (?:professional|doctor|lawyer|specialist)\b",
   2, "C", "Always consult a professional.", era="gpt4", mid="consult-professional")
# marketing and promotional
rx(P, "marketing-cliche", r"\bunlock(?:ing)? (?:your|the) (?:full )?potential\b|\bunlock the full potential of\b", 3, "D",
   "unlock your full potential", mid="unlock-potential")
rx(P, "marketing-cliche", r"\b(?:harness(?:ing)?|leverag(?:e|ing)) the power of\b", 3, "D",
   "harness the power of AI", mid="harness-the-power")
rx(P, "marketing-cliche", r"\bnavigat(?:e|ing) the complexit(?:y|ies) of\b", 3, "D",
   "navigate the complexities of", mid="navigate-complexities")
rx(P, "marketing-cliche", r"\btake [^.]{1,30} to the next level\b", 2, "D", "take your skills to the next level",
   mid="next-level")
rx(P, "marketing-cliche", r"\ba (?:deep dive|comprehensive guide) (?:into|to)\b", 2, "D",
   "A comprehensive guide to Python", mid="comprehensive-guide")
rx(P, "marketing-cliche", r"\brevolutioniz(?:e|es|ing) the way\b|\bgame-changer\b", 3, "D",
   "will revolutionize the way you work", mid="revolutionize-the-way")
rx(P, "marketing-cliche", r"\bembark(?:ing)? on a journey\b|\bjourney of self-discovery\b", 3, "D",
   "embark on a journey", mid="embark-on-journey")
rx(P, "promotional-style", r"\bnestled (?:in|within|among|between)\b|\bin the heart of\b|\bnatural beauty\b", 2, "C",
   "nestled in the heart of the valley", mid="nestled")
rx(P, "promotional-style", r"\b(?:rich (?:history|cultural heritage|tapestry)|diverse array|commitment to)\b", 2, "C",
   "a rich history", era="gpt4", mid="rich-history")
# Pangram list, vendor data (B), no counts
for pat, ex in [
    (r"\bcomplex tapestry\b", "a complex tapestry"),
    (r"\bblur(?:s|red|ring)? the lines? between\b", "blur the line between"),
    (r"\bcan vary depending on the specific\b", "can vary depending on the specific"),
    (r"\bhighly recommend(?:ed)? for anyone\b", "highly recommend for anyone"),
    (r"\bi am writing to provide\b", "I am writing to provide"),
    (r"\bis a compelling read\b", "is a compelling read"),
    (r"\bprofound connection between\b|\boffering profound\b", "offering profound insights"),
    (r"\bread for anyone interested\b", "a must-read for anyone interested"),
    (r"\brecently had the pleasure\b", "recently had the pleasure of"),
    (r"\byou or someone you know\b", "If you or someone you know"),
    (r"\byou(?:'re| are) touching on\b", "You're touching on"),
    (r"\bis a great question\b", "That is a great question"),
    (r"\ba sense of purpose\b", "a sense of purpose"),
    (r"\bare committed to\b", "we are committed to"),
    (r"\bweight of unspoken\b", "the weight of unspoken words"),
]:
    rx(P, "pangram-phrases", pat, 2, "B", ex)

# ---- added from the research notes (docs/research, files 01 and 08) after a coverage audit
rx(P, "chat-openers", r"^[ \t]*absolutely!", 2, "D", "Absolutely! Let's begin.", mid="absolutely-opener")
rx(P, "chat-openers", r"\bhere(?:'s| is) why:", 2, "D", "Here's why:", mid="heres-why")
rx(P, "chat-leftovers", r"\bhope this helps\b", 3, "C", "Hope this helps!", sugg="(delete)", mid="hope-helps-short")
rx(P, "chat-leftovers", r"\bi can(?:'t|not) browse the internet\b", 3, "D", "I can't browse the internet, but",
   mid="cant-browse")
rx(P, "chat-leftovers", r"\bmore detailed breakdown\b|\bhere is a [^.]{0,40}(?:check|verify|confirm)[^.]{0,40}before (?:publishing|submitting)\b",
   3, "C", "Here is a version to check before publishing.", mid="detailed-breakdown")
rx(P, "chat-leftovers", r"\bby (?:doing|using|following|implementing) [^,.]{3,40}, you can\b", 1, "D",
   "By following these steps, you can win.", mid="by-doing-you-can")
rx(P, "inflated-significance", r"\b(?:serves|stands) as (?:a|the) cornerstone of\b", 3, "D",
   "serves as a cornerstone of modern life", mid="cornerstone")
rx(P, "drama-devices", r"\band honestly\?", 2, "D", "And honestly? That's okay.", mid="and-honestly")
rx(P, "marketing-cliche", r"\bat its core\b|\ba nod to\b|\bdive deeper\b|\bworth flagging\b", 1, "D",
   "At its core, it is a tool.", mid="at-its-core")
rx(P, "marketing-cliche", r"\bi want to be careful here\b", 2, "D", "I want to be careful here.", mid="want-to-be-careful")
rx(P, "pangram-phrases", r"\bi hope this (?:email|message) finds you well\b", 2, "B",
   "I hope this email finds you well.", mid="hope-email")
rx(P, "notability-emphasis", r"\b(?:is listed in|their professional profile lists)\b", 2, "C",
   "He is listed in several registries.", mid="is-listed-in")

# ================================================================ STRUCTURAL
S = "structural"
rx(S, "structural-blocks", r"^[ \t]*(?:#+[ \t]*)?\**(?:key takeaways|tl;dr|why it matters|final thoughts)\**[ \t]*:?[ \t]*$", 3, "D",
   "Key takeaways", mid="key-takeaways")
rx(S, "structural-blocks", r"^[ \t]*(?:#+[ \t]*)?\**(?:awards and recognition|challenges and legacy|future outlook|looking ahead)\**[ \t]*$",
   2, "C", "## Future Outlook", mid="stock-headings",
   en="Stock encyclopedic section; 'Awards and recognition' is nearly universal in AI articles.")
rx(S, "structural-blocks", r"^[ \t]*(?:disclaimer|note to reader):", 2, "D", "Disclaimer: results may vary.",
   mid="disclaimer-line")
rx(S, "structural-blocks", r"^[ \t]*option \d+[ \t]*\((?:formal|casual|short|long)[^)]*\)", 3, "D",
   "Option 1 (Formal):", mid="option-n")
rx(S, "structural-blocks", r"^[ \t]*(?:#+[ \t]*)?\**(?:conclusion|in conclusion|in summary|summary)\**[ \t]*:?[ \t]*$", 1, "D",
   "## Conclusion", mid="conclusion-heading",
   en="A summing-up heading in a short text; models add it by default (people use it in scientific papers).")
rx(S, "structural-blocks", r"^[ \t]*(?:#+[ \t]*)?\**(?:the )?(?:bottom line|big picture|takeaway|verdict)\**[ \t]*:", 2, "D",
   "**The bottom line:** buy it.", mid="bottom-line-label")
rx(S, "structural-blocks", r"^[ \t]*remember,\s", 1, "D", "Remember, consistency is key.", mid="closing-remember")
rx(S, "copula-avoidance", r"\b(?:serves|stands|functions|operates) as\b", 2, "C", "serves as a hub",
   sugg="is", mid="serves-as")
rx(S, "copula-avoidance", r"^[A-Z][^.\n]{2,60} refers to\b", 1, "C", "Python refers to a language.",
   mid="refers-to-lead")

# ================================================================ FORMAT
F = "format"
rx(F, "markdown", r"^[ \t]*[-*][ \t]+\*\*[^*\n]{1,40}:?\*\*:?", 3, "B", "- **Scalability:** grows with you",
   mid="bold-label-bullet", en="Bold label at the start of a list item; Pangram: bold type 43x.")
rx(F, "markdown", r"\*\*[^*\n]{2,60}\*\*", 1, "B", "This is **crucial** for success", mid="bold-inline")
# fmt-heading-in-prose removed 2026-12-10: on the dev corpus 17% of human vs 7% of model texts (lift 0.4); READMEs and articles use headings legitimately.
rx(F, "markdown", r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*$", 1, "C", "---", mid="horizontal-rule")
rx(F, "markdown", r"^[ \t]*\d+\.[ \t]+\*\*[^*\n]{1,50}\*\*", 2, "B", "1. **Plan**: decide scope", mid="numbered-bold")
rx(F, "emoji-symbols", r"[✅❌🚀💡✔]", 3, "B", "✅ Save time", mid="check-cross-rocket",
   en="Specific symbols: ✅ 167x, 🚀 26x, ❌ 24x (Pangram). Emoji in general are barely above normal.")
rx(F, "emoji-symbols", r"[0-9]️?⃣", 3, "B", "1️⃣ First step", mid="keycap-digits")
rx(F, "emoji-symbols", r"[→⚠≈─]", 2, "B", "Input → Output", mid="arrows-and-symbols",
   en="Rare symbols: ─ 940x, ≈ 241x, ⚠ 57x, → 48x; may also mean the text was 'humanized'.")
rx(F, "emoji-symbols", r"^#{1,4}\s*[\U0001F300-\U0001FAFF]", 2, "C", "## 🚀 Getting started",
   mid="emoji-heading")
rx(F, "typography", r"\w\s—\s\w", 2, "C", "It works — mostly.", mid="spaced-em-dash",
   en="Spaced em dash; depends on model and date (Gemini 3 Pro uses it less than people).")
rx(F, "typography", r"\w—\w", 1, "B", "It's simple—yet powerful.", mid="unspaced-em-dash")
# fmt-curly-quotes removed 2026-12-10: on the dev corpus 54% of human vs 32% of model texts (lift 0.6); typeset books and word processors produce curly quotes. tec-mixed-quotes still catches pasted text.
rx(F, "typography", r"^(?-i:(?:[A-Z][a-z']*\s){3,}[A-Z][a-z']*)\s*$", 2, "C", "How To Build A Successful Brand",
   mid="title-case-line")
rx(F, "technical-traces", r"[​‌‍⁠  ﻿­]", 2, "B", "zero\u200bwidth",  # noqa: PLE2515 (the literal invisible characters are the pattern)
   sugg="(delete)", mid="invisible-unicode")
rx(F, "technical-traces", r"utm_source=(?:chatgpt\.com|openai|copilot\.com)|referrer=grok\.com", 5, "C",
   "https://example.com/?utm_source=chatgpt.com", sugg="(delete) remove the utm_source parameter", mid="utm-source",
   en="Tracking tag in a link: a chatbot took part in finding the source (does not prove authorship).")
rx(F, "technical-traces", r"contentReference\[oaicite:\d+\]|\bturn\d+(?:search|view)\d+\b", 5, "C",
   "contentReference[oaicite:1]{index=1}", sugg="(delete)", mid="oaicite")
rx(F, "technical-traces", r"↩\d*", 3, "C", "footnote ↩2", mid="backref-arrow")
rx(F, "technical-traces", r"```[a-z]*\n", 2, "C", "```python\n", mid="code-fence-open")
rx(F, "markdown", r"\[https?://[^\]\s]+\]\([^)\s]+\)", 3, "C", "[https://example.org](Example)",
   mid="reversed-link", en="Link with swapped order [url](text): a typical error when copying out of a chat.")
rx(F, "technical-traces", r"\bexample\.com/(?:\w+/)*\w*source\w*\b", 2, "C", "https://example.com/source1",
   mid="example-com-source")
rx(F, "placeholders", r"\[(?:Your|Insert|Add|Describe|Enter|Evidence to be)[^\]\n]{2,50}\]", 4, "C",
   "[Your Email Address]", mid="bracket-placeholder")
rx(F, "placeholders", r"\b(?:20\d\d|19\d\d)-(?:XX|xx)(?:-(?:XX|xx))?\b", 4, "C", "2025-XX-XX", mid="date-placeholder")
rx(F, "placeholders", r"\b(?:INSERT|PASTE)_[A-Z0-9_]{3,40}\b", 4, "C", "INSERT_SOURCE_URL_1",
   mid="upper-placeholder")
rx(F, "placeholders", r"\(Add your [^)]{3,40}\)", 4, "C", "(Add your channel URL here)",
   mid="add-your-placeholder")

# ================================================================ TONAL
T = "tonal"
rx(T, "sycophancy", r"\byou(?:'re| are) absolutely right to\b", 3, "C", "You're absolutely right to ask.",
   mid="right-to")
rx(T, "hype", r"\bthis will revolutionize\b|\bexciting opportunit(?:y|ies) for growth\b", 3, "D",
   "an exciting opportunity for growth", mid="revolutionize")
rx(T, "hype", r"\bempower(?:s|ing)? (?:teams|users|businesses|people) to\b", 2, "D",
   "empower teams to achieve more", mid="empower-teams")
rx(T, "non-commitment", r"\bit(?:'s| is) important to approach this responsibly\b", 2, "D",
   "It's important to approach this responsibly.", mid="approach-responsibly")
rx(T, "faux-casual", r"\b(?:no (?:fluff|nonsense)|lowkey|real talk)\b", 1, "D", "No fluff, just results.",
   mid="faux-casual-slang")
rx(T, "sycophancy", r"\bi apologi[sz]e for (?:the|any) (?:confusion|inconvenience|misunderstanding)\b", 2, "D",
   "I apologize for the confusion.", mid="apologize-confusion")
rx(T, "sycophancy", r"\b(?:great|excellent|smart|wise) (?:choice|move|decision)[!.]", 1, "D",
   "Great choice!", mid="great-choice")
rx(T, "sycophancy", r"\brest assured\b", 1, "D", "Rest assured, we are on it.", mid="rest-assured")
rx(T, "hype", r"\bwe(?:'re| are) (?:thrilled|excited|delighted|proud|pleased) to (?:announce|introduce|share)\b", 2, "D",
   "We are thrilled to announce", mid="thrilled-to-announce")
rx(T, "hype", r"\b(?:dedicated|committed) to (?:providing|delivering|excellence|serving)\b", 2, "D",
   "dedicated to providing exceptional service", mid="dedicated-to-providing")
rx(T, "hype", r"\b(?:we are|i am|i'm) passionate about\b", 1, "D", "We are passionate about quality.",
   mid="passionate-about")
rx(T, "non-commitment", r"\b(?:may|might|could) potentially\b", 1, "D", "may potentially lead to", mid="hedge-potentially")

# ================================================================ FICTION
FI = "fiction"
rx(FI, "fiction-cliches", r"\b(?:barely|hardly) above a whisper\b", 3, "D", "Her voice was barely above a whisper.",
   mid="barely-above-whisper")
rx(FI, "fiction-cliches", r"\bair (?:was|hung) thick with (?:tension|anticipation|unspoken)\b", 3, "D",
   "The air was thick with tension.", mid="air-thick")
rx(FI, "fiction-cliches", r"\bshiver ran down (?:her|his|their) spine\b", 3, "D",
   "A shiver ran down her spine.", mid="shiver-spine")
rx(FI, "fiction-cliches", r"\bsmile tugged at the corners? of (?:her|his|their) (?:lips|mouth)\b", 3, "D",
   "A smile tugged at the corners of his lips.", mid="smile-tugged")
rx(FI, "fiction-cliches", r"\beyes (?:sparkling|twinkling|dancing) with (?:mischief|amusement|excitement)\b", 2, "D",
   "eyes sparkling with mischief", mid="eyes-sparkling")
rx(FI, "fiction-cliches", r"\blittle did (?:they|he|she|we) know\b", 3, "D", "Little did they know...",
   mid="little-did-they-know")
rx(FI, "fiction-cliches", r"\bfor the first time in (?:a )?(?:long time|years)\b|\bsomething (?:shifted|stirred)\b",
   2, "D", "For the first time in a long time", mid="first-time-in-a-long-time")
rx(FI, "fiction-cliches", r"\bmaybe, just maybe\b", 2, "D", "Maybe, just maybe, it would work.",
   mid="maybe-just-maybe")
rx(FI, "fiction-cliches", r"\btestament to the resilience of the human spirit\b", 3, "D",
   "a testament to the resilience of the human spirit", mid="resilience-human-spirit")
rx(FI, "fiction-cliches", r"\bbreath (?:she|he|they) (?:didn't|had not|hadn't) (?:know|realized) (?:she|he|they) (?:was|were|had been) holding\b",
   3, "D", "a breath she didn't know she was holding", mid="breath-holding")
words(FI, "fiction-names", ["elara:1:D", "lyra:1:D", "kael:1:D", "seraphina:2:D", "thorne:1:D"])
rx(FI, "fiction-names", r"\b(?:dr\.? )?evelyn reed\b|\bsarah chen\b", 1, "D", "Dr. Evelyn Reed", mid="reed-chen",
   en="A name models often pick; Pangram: 60–70% of names in articles are Emily or Sarah (method not disclosed).")
rx(FI, "fiction-imagery", r"\b(?:whisper|echo|hum) of the (?:wind|city|night|past|forest)\b", 2, "D",
   "the whisper of the wind", mid="whisper-of-the")
rx(FI, "fiction-imagery", r"\b(?:flicker|shimmer) of (?:light|hope|doubt|fear|moonlight|recognition)\b", 2, "D",
   "a flicker of hope", mid="flicker-of")
rx(FI, "fiction-imagery", r"\b(?:dance|symphony) of (?:light|shadows|colors|flavors|colours)\b", 2, "D",
   "a symphony of flavors", mid="symphony-of")
# Added 2026-12-10 (plan 3.3.1): more stock prose, all grade D (from memory, not measured). Weights stay 1-2
# because human fiction uses several of these too (heart skipped a beat, couldn't help but).
rx(FI, "fiction-cliches", r"\b(?:silence|quiet) (?:stretched|hung heavy)\b|\bthe silence was deafening\b", 2, "D",
   "The silence stretched between them.", mid="silence-stretched")
rx(FI, "fiction-cliches", r"\b(?:tension|electricity|energy) crackled\b|\bcrackled with (?:tension|energy|electricity)\b",
   2, "D", "Tension crackled between them.", mid="tension-crackled")
rx(FI, "fiction-cliches", r"\bin that moment,? (?:she|he|they|i) (?:realized|understood|knew)\b", 2, "D",
   "In that moment, she realized it was over.", mid="in-that-moment")
rx(FI, "fiction-cliches", r"\b(?:couldn't|could not|can't|cannot) help but (?:smile|feel|wonder|notice|laugh)\b", 1, "D",
   "She couldn't help but smile.", mid="couldnt-help-but")
rx(FI, "fiction-cliches", r"\bsteel(?:ed|s|ing)? (?:herself|himself|themselves|myself)\b", 1, "D",
   "She steeled herself.", mid="steeled-herself")
rx(FI, "fiction-cliches", r"\bthe weight of (?:his|her|their|the|my) (?:words|decision|silence|world|responsibility|loss|choice)\b",
   2, "D", "the weight of her decision", mid="weight-of-decision")
rx(FI, "fiction-cliches", r"\b(?:a |the )?(?:whirlwind|rollercoaster|roller coaster|maelstrom|kaleidoscope|cacophony|mosaic) of\b",
   2, "D", "a whirlwind of emotions", mid="whirlwind-of")
rx(FI, "fiction-cliches", r"\b(?:whatever|what) (?:came next|lay ahead|the future held|awaited them)\b", 2, "D",
   "Together, they would face whatever came next.", mid="whatever-came-next")
rx(FI, "fiction-cliches", r"\bunbeknownst to (?:him|her|them|everyone|the others)\b", 2, "D",
   "Unbeknownst to her, someone was watching.", mid="unbeknownst")
rx(FI, "fiction-cliches", r"\btime (?:seemed to|itself seemed to) (?:slow|stand still|stop)\b|\bthe world (?:around (?:her|him|them) )?(?:faded|fell away|narrowed)\b",
   2, "D", "Time seemed to slow.", mid="time-slowed")
rx(FI, "fiction-cliches", r"\ba single tear (?:rolled|slid|traced|ran|fell)\b", 2, "D",
   "A single tear rolled down her cheek.", mid="single-tear")
rx(FI, "fiction-cliches", r"\bheart (?:skipped a beat|hammered in (?:her|his|their) chest|pounded in (?:her|his|their) chest)\b",
   1, "D", "Her heart skipped a beat.", mid="heart-skipped")
rx(FI, "fiction-cliches", r"\bthe kind of (?:silence|quiet|stillness) that\b", 2, "D",
   "the kind of silence that follows a funeral", mid="kind-of-silence")
rx(FI, "fiction-imagery", r"\b(?:smell|scent|tang) of ozone\b|\bozone (?:in|on) the air\b", 2, "D",
   "the faint smell of ozone", mid="ozone")
rx(FI, "fiction-imagery", r"\bdust motes (?:danced|swirled|floated|drifted)\b", 2, "D",
   "Dust motes danced in the sunbeam.", mid="dust-motes")
rx(FI, "fiction-imagery", r"\bshadows (?:danced|stretched|crept|lengthened)\b|\bdancing shadows\b", 2, "D",
   "Shadows danced on the walls.", mid="shadows-danced")
rx(FI, "fiction-imagery", r"\bpainting the (?:sky|horizon|clouds) in\b|\bhues of (?:orange|pink|gold|crimson|amber|purple)\b",
   2, "D", "painting the sky in hues of orange and pink", mid="painting-the-sky")
rx(FI, "fiction-imagery", r"\b(?:wind|trees|leaves|walls) whispered (?:secrets|stories|promises)\b|\bwhispering secrets\b",
   2, "D", "The wind whispered secrets.", mid="whispered-secrets")
words(FI, "fiction-names", ["aria:1:D", "kaelen:1:D", "aldric:1:D", "theron:1:D", "lysander:1:D", "aurelia:1:D"])

# ---------------------------------------------------------------- suggestions
# Replacement hints live in suggestions_data.py (id -> text); inline "=suggestion" in words() wins.
sys.path.insert(0, str(Path(__file__).parent))
from suggestions_data import SUGGESTIONS

_all_ids = {m["id"] for items in store.values() for m in items}
_bad = sorted(set(SUGGESTIONS) - _all_ids)
assert not _bad, f"suggestions for unknown ids: {_bad}"
for _items in store.values():
    for _i, _m in enumerate(_items):
        if "suggestion" in _m or _m["id"] not in SUGGESTIONS:
            continue
        _new = {}
        for _k, _v in _m.items():
            if _k in ("explanation_en", "added") and "suggestion" not in _new:
                _new["suggestion"] = SUGGESTIONS[_m["id"]]
            _new[_k] = _v
        _items[_i] = _new

# ---------------------------------------------------------------- write
def dump(obj, header=""):
    return header + yaml.safe_dump(obj, allow_unicode=True, sort_keys=False, width=100)


(OUT / "markers").mkdir(parents=True, exist_ok=True)
fam = {k: {"explanation_en": v} for k, v in FAMILIES.items()}
(OUT / "families.yaml").write_text(dump(fam, "# Default explanations per family. A marker may override them.\n"), encoding="utf-8")
HEADERS = {
    "lexical": "# Evidence grades: A measured (Kobak, Reinhart), B vendor data (Pangram), C editor consensus (Wikipedia), D from memory.\n"
               "# Left out on purpose: words too common to mean anything alone (within, across, particularly, potential,\n"
               "# findings, insights, exhibited, key, challenge, steady, practical, matters) and words that are normal technical\n# vocabulary (highlight, ecosystem). See docs/dictionary-notes.md.\n",
}
total = 0
for cat, items in store.items():
    (OUT / "markers" / f"{cat}.yaml").write_text(
        dump({"category": cat, "markers": items}, HEADERS.get(cat, "")), encoding="utf-8")
    total += len(items)
    print(cat, len(items))
print("total", total)
