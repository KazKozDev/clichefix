// clichefix engine for the browser: a port of the Python package (dictionary matcher, whole-text detectors, score
// formula, modes, eras, filters, safe fixes, anti-prompt, commit-message and source-comment preparation).
// Same results as `clichefix check` without the optional spaCy / classifier extras. Runs offline; nothing is sent anywhere.
"use strict";

const SATURATION = 35, MIN_WORDS = 500, SIGNAL_UNIT = 3.0, DIVERSITY_STEP = 0.1, REPEAT_FREE = 2, REPEAT_STEP = 0.15, REPEAT_CAP = 2.0;
const SHORT_TEXT_WORDS = 150;
const CATEGORIES = ["lexical", "phrasal", "structural", "format", "tonal", "fiction"];
const ERAS = ["gpt4", "gpt4o", "gpt5", "gpt6"];
const ERA_STARTS = [["gpt4", 2023, 1], ["gpt4o", 2024, 7], ["gpt5", 2025, 7], ["gpt6", 2026, 7]];

// Python's \b, \w and \d understand every script; JavaScript's only ASCII. uni() rewrites them so both give the same hits.
const WORDCH = "\\p{L}\\p{N}_";
function uni(src) {
  let out = "", inClass = false;
  for (let i = 0; i < src.length; i++) {
    const ch = src[i];
    if (ch === "\\") {
      const n = src[++i];
      if (n === "b" && !inClass) out += "(?:(?<=[" + WORDCH + "])(?![" + WORDCH + "])|(?<![" + WORDCH + "])(?=[" + WORDCH + "]))";
      else if (n === "B" && !inClass) out += "(?:(?<=[" + WORDCH + "])(?=[" + WORDCH + "])|(?<![" + WORDCH + "])(?![" + WORDCH + "]))";
      else if (n === "w") out += inClass ? WORDCH : "[" + WORDCH + "]";
      else if (n === "W" && !inClass) out += "[^" + WORDCH + "]";
      else if (n === "d") out += "\\p{Nd}";
      else out += "\\" + n;
      continue;
    }
    if (ch === "[" && !inClass) inClass = true; else if (ch === "]" && inClass) inClass = false;
    out += ch;
  }
  return out;
}
function U(re) { return new RegExp(uni(re.source), re.flags.includes("u") ? re.flags : re.flags + "u"); }

const NOTICEABLE_AT = 40, FICTION_NOTICEABLE_AT = 29; // fiction flags earlier; academic cut is modes.academic.cut
function labelFor(score, mode, modeRow) {
  const cut = mode === "fiction" ? FICTION_NOTICEABLE_AT : (modeRow && modeRow.cut) || NOTICEABLE_AT;
  return score < 15 ? "clean" : score < cut ? "light" : score < 70 ? "noticeable" : "strong";
}
function blank(s) { return s.replace(/[^\n]/g, " "); }
function spaces(s) { return " ".repeat(s.length); }
function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
function splitlines(s) { const a = s.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/); if (a.length && a[a.length - 1] === "") a.pop(); return a; }
function isUpper(ch) { return !!ch && ch !== ch.toLowerCase() && ch === ch.toUpperCase(); }

// ------------------------------------------------------------------ spans that are never checked (context.py)
const IGNORE_NEXT = U(/^.*clichefix:\s*ignore-next(?![\w-]).*(?:\n.*)?/gim), IGNORE_LINE = U(/^.*clichefix:\s*ignore(?![\w-]).*$/gim);
function maskExcluded(text, skipQuotes) {
  skipQuotes = skipQuotes || "block";
  const pats = [/```[\s\S]*?```/g, /<!--\s*clichefix:\s*off\s*-->[\s\S]*?<!--\s*clichefix:\s*on\s*-->/gi,
                /`[^`\n]+`/g, IGNORE_NEXT, IGNORE_LINE];
  if (skipQuotes === "block" || skipQuotes === "all") pats.push(/^[ \t]*>.*$/gm);
  if (skipQuotes === "all") pats.push(/"[^"\n]{12,}"|“[^”\n]{12,}”/g);
  for (const p of pats) text = text.replace(p, blank);
  return text;
}

function phraseSpans(text, phrases) {
  const spans = [];
  for (const phrase of phrases || []) {
    const body = String(phrase).trim().split(/\s+/).filter(Boolean).map(escapeRe).join("\\s+");
    if (!body) continue;
    const re = new RegExp("(?<![\\p{L}\\p{N}_])" + body + "(?![\\p{L}\\p{N}_])", "giu");
    for (const h of text.matchAll(re)) spans.push([h.index, h.index + h[0].length]);
  }
  return spans;
}

// ------------------------------------------------------------------ dictionary matcher (matcher.py)
// markers arrive with a ready JS pattern (`js`) built by the exporter; `exclude` lists legitimate contexts
function compile(markers) {
  const out = [];
  for (const m of markers) {
    try {
      out.push({
        m, re: new RegExp(uni(m.js), m.cs ? "gmu" : "gimu"),
        ex: (m.exclude || []).map(p => new RegExp("(?<![\\p{L}\\p{N}_])" + p.trim().split(/\s+/).map(escapeRe).join("\\s+") + "(?![\\p{L}\\p{N}_])", "giu")),
      });
    } catch (e) { /* a pattern this browser cannot compile is skipped, never fatal, but not silently */
      console.warn("clichefix: skipping marker " + (m && m.id) + " (pattern does not compile):", e);
    }
  }
  return out;
}

function findMatches(text, compiled) {
  const found = [];
  for (const { m, re, ex } of compiled) {
    const allowed = [];
    if (ex.length) for (const r of ex) { r.lastIndex = 0; for (const h of text.matchAll(r)) allowed.push([h.index, h.index + h[0].length]); }
    re.lastIndex = 0;
    for (const h of text.matchAll(re)) {
      if (!h[0].length) continue;
      const s = h.index, e = s + h[0].length;
      if (allowed.some(([a, b]) => a <= s && e <= b)) continue;
      found.push({ id: m.id, category: m.category, start: s, end: e, text: h[0], weight: m.weight, why: m.why, suggestion: m.suggestion || null });
    }
  }
  found.sort((a, b) => a.start - b.start || (b.end - b.start) - (a.end - a.start));
  return found;
}

// ------------------------------------------------------------------ homoglyph folding (homoglyphs.py)
// Same subset of Unicode UTS #39 confusables as the Python package; applied only to words that mix
// Latin letters with look-alikes, same length result so offsets stay valid.
const HOMOGLYPH_TABLE = {
  "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
  "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
  "У": "Y", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S",
  "ο": "o", "ν": "v", "ι": "i", "ρ": "p", "α": "a",
  "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N",
  "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
};
const HOMOGLYPH_ID = "det-homoglyph";
const HOMOGLYPH_WEIGHT = 1.0;
const HOMOGLYPH_WHY = "A word that mixes Latin letters with look-alikes from another alphabet (Cyrillic, Greek). It reads the same but hides the word from text checks.";
const HOMOGLYPH_SUGGESTION = "(replace the look-alike letters with Latin ones)";
const HOMOGLYPH_WORD = /[\p{L}]+/gu;
const ASCII_LETTER = /[A-Za-z]/;
function foldWord(w) {
  return w.split("").map(ch => HOMOGLYPH_TABLE[ch] || ch).join("");
}
function isMixedWord(w) {
  return ASCII_LETTER.test(w) && foldWord(w) !== w;
}
function fold(text) {
  return text.replace(HOMOGLYPH_WORD, w => isMixedWord(w) ? foldWord(w) : w);
}
function mixedAlphabetSpans(text) {
  const out = [], re = new RegExp(HOMOGLYPH_WORD.source, "gu");
  let m;
  while ((m = re.exec(text)) !== null) {
    if (isMixedWord(m[0])) out.push([m.index, re.lastIndex]);
  }
  return out;
}

// ------------------------------------------------------------------ text helpers for the detectors (detectors/_text.py)
const WORD = /[A-Za-z][A-Za-z'’-]*|\d+(?:[.,]\d+)*/g;
const SENT_SPLIT = /(?<=[.!?])["')\]”’]*\s+(?=["'(\[“‘]?[A-Z0-9])/;
const LIST_ITEM = /^\s*(?:[-*+•]|\d+[.)])\s+/;
const HEADING = /^\s*#{1,6}\s+/;

function prose(text) {
  text = text.replace(/!\[[^\]\n]*\]\([^)\n]*\)/g, spaces);
  text = text.replace(/\[([^\]\n]+)\]\(([^)\n]*)\)/g, (m, t) => " " + t + " ".repeat(m.length - t.length - 1));
  for (const p of [/https?:\/\/\S+|www\.\S+/g, /<[^>\n]{1,200}>/g, /^(?:(?: {4}|\t)\S.*|\s*(?:\$|>>>|#!)\s.*|\s*\|.*\|\s*)$/gm]) text = text.replace(p, spaces);
  return text;
}
function words(text) { return text.match(WORD) || []; }
function paragraphs(text) {
  const out = [];
  for (const block of text.split(/\n\s*\n/)) {
    const lines = splitlines(block).filter(l => l.trim());
    if (!lines.length) continue;
    if (lines.every(l => HEADING.test(l) || LIST_ITEM.test(l) || l.trimStart().startsWith("|"))) continue;
    out.push(lines.map(l => l.trim()).join(" "));
  }
  return out;
}
function sentences(text) {
  let out = [];
  for (const para of paragraphs(text)) out = out.concat(para.split(SENT_SPLIT).filter(s => words(s).length >= 2));
  return out;
}
function listItems(text) {
  const runs = []; let cur = [];
  for (const line of splitlines(text)) {
    if (LIST_ITEM.test(line)) cur.push(line.replace(LIST_ITEM, "").trim());
    else if (cur.length) { runs.push(cur); cur = []; }
  }
  if (cur.length) runs.push(cur);
  return runs;
}
function fsum(values) { let s = 0, c = 0; for (const x of values) { const t = s + x; c += Math.abs(s) >= Math.abs(x) ? (s - t) + x : (x - t) + s; s = t; } return s + c; }
function cv(values) {
  if (values.length < 2) return 0;
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  if (mean === 0) return 0;
  const variance = fsum(values.map(v => (v - mean) ** 2)) / values.length;
  return Math.sqrt(variance) / mean;
}
const r3 = v => Math.round(v * 1000) / 1000;
const r2 = v => Math.round(v * 100) / 100;
function signal(id, category, family, weight, evidence, value, threshold, why) { return { id, category, family, weight, evidence, value, threshold, why }; }

// ------------------------------------------------------------------ detectors (detectors/*.py)
function detRhythm(text) {
  const out = [];
  if (words(text).length < 150) return out;
  const sents = sentences(text);
  if (sents.length >= 8) {
    const value = cv(sents.map(s => words(s).length));
    for (const [limit, weight] of [[0.30, 1.0], [0.40, 0.5]]) if (value < limit) {
      out.push(signal("rhy-sentence-length", "structural", "rhythm", weight, "D", r3(value), limit, "Even sentence length: almost no very short or very long sentences.")); break;
    }
  }
  const paras = paragraphs(text);
  if (paras.length >= 5) {
    const value = cv(paras.map(p => words(p).length));
    if (value < 0.25) out.push(signal("rhy-paragraph-length", "structural", "rhythm", 1.0, "D", r3(value), 0.25, "Paragraphs of nearly equal length; human paragraph length varies more."));
  }
  return out;
}

const ITEM = "[A-Za-z'’-]+(?: [A-Za-z'’-]+){0,2}";
const TRIAD = U(new RegExp("\\b(?<a>" + ITEM + "), (?<b>" + ITEM + "),? (?:and|or) (?<c>" + ITEM + ")\\b", "g"));
const FUNCTION = new Set(["a", "an", "the", "to", "of", "in", "on", "at", "for", "with", "by", "from", "as", "that", "which", "this", "these", "those", "it", "its"]);
const AUX = new Set(["is", "are", "was", "were", "be", "been", "has", "have", "had", "will", "would", "can", "could", "do", "does", "did"]);
const FILLER_ITEMS = new Set(["more", "others", "etc", "so on", "the like"]);
const LEADIN_START = U(/^(?:such as|including|like|e\.g\.|for example|for instance|namely)\b/i);
const EXAMPLE_LEADIN = /(?:such as|including|like|e\.g\.|for example|for instance|namely)\s*$/i;
const CONNECTORS = ["moreover", "furthermore", "additionally", "in addition", "notably", "importantly", "ultimately", "overall"];
const ANNOUNCE = U(/\b(?:this|the) (?:article|essay|post|guide|piece|section|document)\b[^.]{0,40}\b(?:will |aims? to |explores?|examines?|discusses?|covers?|looks? at|outlines?)|\bin this (?:article|essay|post|guide|piece)\b|\b(?:let's|let us|we will|we'll|i will|i'll) (?:explore|examine|look|dive|walk|break|discuss|cover)\b|\bhere(?:'s| is) (?:what|how|why)\b|\bthree (?:key |main |important )?(?:ways|things|reasons|steps|factors|tips|lessons)\b/i);
const ORDINAL = U(/^(?:first(?:ly)?|second(?:ly)?|third(?:ly)?|fourth|finally|lastly)\b/i);
const CLOSING = U(/^(?:in (?:conclusion|summary|short|the end)|to (?:sum up|summari[sz]e|conclude)|overall|ultimately|at the end of the day|the (?:key )?takeaway|remember)\b/i);
const MORAL = U(/^(?:(?:this|that|these|those) (?:shows?|highlights?|underscores?|demonstrates?|reminds?|means|is why|makes|ensures|reflects|proves|illustrates)\b|(?:that's|this is) (?:why|how|what)\b|(?:in short|in essence|ultimately|after all|by doing so|in doing so|in this way|together|thus|therefore|simply put)\b|the (?:key )?(?:takeaway|lesson|result) is\b|it(?:'s| is) (?:all )?about\b)/i);
const QA = U(/\?\s+(?:Because|Simply|Put simply|The answer is|The reason is)\b/g);

function nameLike(item) { return /\d|[a-z][A-Z]/.test(item) || isUpper(item.slice(0, 1)); }
function isRhetoricalTriad(text, m) {
  const g = m.groups, items = [g.a, g.b, g.c];
  if (items.some(it => FUNCTION.has(it.split(" ").pop().toLowerCase()))) return false;
  if (items.some(it => it.toLowerCase().split(/\s+/).some(w => AUX.has(w)))) return false;
  if (FILLER_ITEMS.has(g.c.toLowerCase()) || FILLER_ITEMS.has(g.b.toLowerCase())) return false;
  if (/\d|[a-z][A-Z]/.test(items.join(" "))) return false;
  if (nameLike(g.b) && nameLike(g.c)) return false;
  if (LEADIN_START.test(g.a)) return false;
  return !EXAMPLE_LEADIN.test(text.slice(Math.max(0, m.index - 16), m.index));
}
function countTriads(text) { let n = 0; for (const m of text.matchAll(TRIAD)) if (isRhetoricalTriad(text, m)) n++; return n; }

function detStructure(text) {
  const out = [];
  const nWords = words(text).length;
  for (const m of text.matchAll(QA)) out.push({ id: "det-question-then-answer", category: "structural", start: m.index, end: m.index + m[0].length, text: m[0], weight: 2.0,
    why: "Rhetorical question answered at once: artificial drama.", suggestion: null });
  const sg = (id, family, weight, ev, value, thr, why) => out.push(signal(id, "structural", family, weight, ev, r3(value), thr, why));
  if (nWords >= 150) {
    const per10k = countTriads(text) / nWords * 10000;
    for (const [limit, weight] of [[40, 2.0], [25, 1.0]]) if (per10k >= limit) { sg("str-triads", "rule-of-three", weight, "B", per10k, limit, "Many lists of three; about 4x the human rate in Pangram's data."); break; }
  }
  const paras = paragraphs(text);
  if (paras.length >= 4) {
    const opening = paras.filter(p => CONNECTORS.some(c => p.toLowerCase().startsWith(c))).length / paras.length;
    if (opening >= 0.3) sg("str-connector-openers", "connector-openers", 2.0, "D", opening, 0.3, "Paragraphs open with connectors (Moreover, Additionally...).");
  }
  if (paras.length >= 5) {
    const punch = paras.filter(p => words(p).length <= 8 && /[.!?]$/.test(p.trim()) && (p.match(/[.!?]/g) || []).length <= 1);
    if (punch.length >= 3 && punch.length / paras.length >= 0.25) sg("str-punchline-paragraphs", "drama-devices", 1.0, "D", punch.length / paras.length, 0.25, "Many one-line punchline paragraphs.");
  }
  if (paras.length >= 4) {
    const announce = ANNOUNCE.test(paras[0]);
    const ordinals = new Set();
    for (const p of paras.slice(1, -1)) { const om = p.match(ORDINAL); if (om) ordinals.add(om[0].toLowerCase().replace(/ly$/, "")); }
    const closing = CLOSING.test(paras[paras.length - 1]);
    const parts = (announce ? 1 : 0) + (ordinals.size >= 3 ? 1 : 0) + (closing ? 1 : 0);
    if (parts === 3 || (parts === 2 && ordinals.size >= 3)) sg("str-essay-scheme", "essay-scheme", parts === 3 ? 2.0 : 1.0, "D", parts, 3,
      "Stock essay scheme: announced topic, ordinal body paragraphs (First, Second, Third), closing moral.");
  }
  const longParas = paras.filter(p => sentences(p).length >= 3);
  if (longParas.length >= 4) {
    const morals = longParas.filter(p => { const s = sentences(p); return MORAL.test(s[s.length - 1]); }).length / longParas.length;
    for (const [limit, weight] of [[0.6, 2.0], [0.4, 1.0]]) if (morals >= limit) {
      sg("str-paragraph-morals", "paragraph-morals", weight, "D", morals, limit, "Most paragraphs end in a summing-up sentence (This shows..., Ultimately...): a mini-conclusion by template."); break;
    }
  }
  for (const run of listItems(text)) {
    const firsts = run.filter(it => it.split(/\s+/).filter(Boolean).length).map(it => it.split(/\s+/).filter(Boolean)[0].toLowerCase());
    if (firsts.length >= 3 && new Set(firsts).size === 1 && firsts[0].endsWith("ing")) {
      sg("str-parallel-bullets", "rule-of-three", 2.0, "D", firsts.length, 3, "List items all start with the same -ing word."); break;
    }
  }
  return out;
}

const DEVICE = U(/\bnot (?:just|only|merely)\b|\b(?:isn't|is not|wasn't) (?:just )?about\b|\bit(?:'s| is) not\b/gi);
const STOP = new Set(["a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "it", "its", "this", "that", "these", "those", "i", "you", "he", "she", "we", "they", "my", "your", "his", "her", "our", "their", "not", "no", "so", "if", "then", "than", "there", "here", "have", "has", "had", "do", "does", "did", "can", "could", "will", "would", "should", "may", "might"]);
function detRepetition(text) {
  const out = [];
  const count = (text.match(DEVICE) || []).length;
  if (count >= 3) out.push(signal("rep-negative-parallelism", "structural", "negative-parallelism", 2.0, "D", count, 3.0, "The 'not X but Y' device repeated several times in one text."));
  const toks = words(text).map(w => w.toLowerCase());
  if (toks.length >= 200) {
    const grams = new Map();
    for (let i = 0; i < toks.length - 4; i++) { const k = toks.slice(i, i + 5).join(" "); grams.set(k, (grams.get(k) || 0) + 1); }
    let repeated = 0;
    for (const [g, c] of grams) if (c >= 3 && g.split(" ").filter(t => !STOP.has(t)).length >= 4) repeated++;
    if (repeated >= 3) out.push(signal("rep-phrases", "structural", "repetition", 2.0, "D", repeated, 3.0, "The same five-word phrases recur three or more times."));
  }
  return out;
}

const NUMBER = U(/\b\d[\d.,]*\b/g);
function detSpecificity(text) {
  const n = words(text).length;
  if (n < 200) return [];
  let concrete = (text.match(NUMBER) || []).length;
  for (const sent of sentences(text)) concrete += sent.split(/\s+/).filter(Boolean).slice(1).filter(w => /^[A-Z][a-z]{2,}/.test(w) && w !== "I").length;
  const value = concrete / n;
  if (value >= 0.015) return [];
  return [signal("spe-low-concreteness", "tonal", "vagueness", 1.0, "D", Math.round(value * 10000) / 10000, 0.015, "Almost no numbers, names or concrete titles: generalities instead of facts.")];
}

const SMALL = new Set(["a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with", "by", "from", "as", "is", "vs", "via", "nor"]);
function titleCase(line) {
  const ws = (line.match(/[A-Za-z][A-Za-z'’-]*/g) || []).filter(w => !SMALL.has(w.toLowerCase()));
  return ws.length >= 3 && ws.every(w => /[A-Z]/.test(w[0]));
}
function detTechnical(text) {
  const out = [];
  const n = words(text).length;
  const tec = (id, weight, ev, value, thr, why) => out.push(signal(id, "format", "typography", weight, ev, r3(value), thr, why));
  if (n >= 150) {
    const dashes = (text.match(/—/g) || []).length;
    const per10k = dashes / n * 10000;
    for (const [limit, weight] of [[30, 3.0], [15, 2.0]]) if (dashes >= 3 && per10k >= limit) {
      tec("tec-em-dash-density", weight, "B", per10k, limit, "High em-dash density (humans: 2-5 per 10,000 words). Depends on model and date: Gemini 3 Pro uses fewer than humans."); break;
    }
  }
  if (/"[^"\n]{2,}"/.test(text) && /[“”][^“”\n]{2,}[“”]/.test(text)) tec("tec-mixed-quotes", 2.0, "C", 1.0, 1.0, "Both straight and curly quotes in one text: a sign of pasted text.");
  const heads = [...text.matchAll(/^#{1,6}\s+(.+)$/gm)].map(m => m[1]);
  if (heads.length >= 3 && heads.filter(titleCase).length / heads.length >= 0.8) tec("tec-title-case-headings", 2.0, "C", heads.filter(titleCase).length / heads.length, 0.8, "Every heading in Title Case.");
  return out;
}

const PARTICIPLE = U(/,\s+(?!including\b|according\b|following\b|regarding\b|during\b|being\b)[a-z]{3,}ing\b/g);
function detSyntax(text) {
  const n = words(text).length;
  if (n < 200) return [];
  const per1k = (text.match(PARTICIPLE) || []).length / n * 1000;
  for (const [limit, weight] of [[10, 2.0], [6, 1.0]]) if (per1k >= limit)
    return [signal("syn-participial-clauses", "structural", "syntax", weight, "A", r2(per1k), limit, "Many comma-led participial clauses; instruction-tuned models use them 2-5x more than people. Threshold is a rough proxy.")];
  return [];
}

const HUMAN = U(/\b(?:very|perhaps|tends? to|in order to|the fact that|as a result of|all of the|a part of|one of the best|is the only|was the first)\b/gi);
function detHuman(text) {
  const n = words(text).length;
  if (n < 150) return [];
  const per1k = (text.match(HUMAN) || []).length / n * 1000;
  if (per1k < 3) return [];
  return [signal("hum-plain-constructions", "human", "human-traits", -1.0, "C", r2(per1k), 3.0, "Plain, categorical constructions (very, perhaps, in order to, the only...) are more typical of human writing.")];
}

function mattr(text) {
  const ws = text.toLowerCase().match(/[a-z']+/g) || [];
  if (ws.length < 150) return null;
  const parts = [];
  for (let i = 0; i + 100 <= ws.length; i += 10) parts.push(new Set(ws.slice(i, i + 100)).size / 100);
  return fsum(parts) / parts.length;
}
function detDiversity(text) {
  const value = mattr(text);
  if (value === null) return [];
  for (const [limit, weight] of [[0.76, 3.0], [0.735, 2.0], [0.72, 1.0]]) if (value >= limit)
    return [signal("div-rich-vocabulary", "structural", "diversity", weight, "D", r3(value), limit, "Very varied vocabulary: words are rarely reused, as in model text (people repeat themselves more).")];
  return [];
}

const BATCH_VERB = U(/\b(?:is|are|was|were|been|has|have|had|shows?|showed|emerged|means|requires|required|found|revealed|supports?|suggests?|includes?|remains|became|becomes|increased|decreased|appears?|seems?|can|could|will|would|makes?|made)\b/i);
const BATCH_LABEL = U(/https?:\/\/|www\.|\b(?:Figure|Table|Note|Warning|Step)\b/i);
const BATCH_PIVOT = U(/\bnot\b[^.]{0,40}\bat all but\b|n't really\b[^.]{0,40}\bjust\b|\bdidn't\b[^.]{0,50},\s*just\b/i);
function batchSpan(text, snippet) {
  const start = snippet ? text.indexOf(snippet) : -1;
  if (start < 0) return null;
  return { start, end: start + snippet.length, text: snippet };
}
function batchMatch(id, category, weight, text, snippet, why, suggestion) {
  const span = batchSpan(text, snippet);
  if (!span) return null;
  return { id, category, start: span.start, end: span.end, text: span.text, weight, why, suggestion };
}
const BATCH_ANNOUNCE = U(/(?:^|[.!?]\s+|\n)(?:This|The) (?:study|paper|release|section|guide|update|issue|article|post|document|report)\b[^.]{0,50}?\b(?:examined|examines|adds|added|walks|follows|explored|explores|looks at|shows|showed|updates|introduces|describes|compares|found)\b/im);
const BATCH_PRESS = U(/\b(?:today announced|pleased to announce|for immediate release|notes to editors)\b/i);
const BATCH_CLOSER = U(/\bnow that you\b|\blet['’]s get into it\b|\bfeel the difference\b|\bAlso fixed in this release\b|\b(?:First up|Further down,|Next steps)\b|^Keywords\s*:/im);
const BATCH_BY = U(/^By\b[^.]{0,40}\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b/i);
const BATCH_SCENE = U(/\bthe colou?r of\b|\blearned the name of\b/i);
const BATCH_RULE3 = /^([^,.]{2,40}),\s*[^,.]{2,40},\s*(?:and|or)\s+[^,.]{2,40}$/;
const STOCK_WHY = "A stock frame (an announcement opening, a press line, or a closer). From the dev error-rule list. Alone on dev: +8 model, +1 human. Grade C.";
const SCENE_WHY = "A scene opener: a byline with a month, or a stock phrase such as the colour of. From the dev error-rule list. Alone on dev: +5 model, +0 human. Grade C.";
const RULE3_WHY = "A whole sentence that is only a list of three. From the Wikipedia sign list. Alone on dev: +5 model, +0 human. Grade C. Separate from str-triads.";
function earliest(text, regs) {
  let best = null;
  for (const re of regs) {
    const hit = text.match(re);
    if (hit && (best === null || hit.index < best.index)) best = hit;
  }
  return best;
}
function detRestored(text) {
  const out = [];
  const stock = earliest(text, [BATCH_ANNOUNCE, BATCH_PRESS, BATCH_CLOSER]);
  if (stock) { const m = batchMatch("rule-stock_frame", "phrasal", 3.0, text, stock[0], STOCK_WHY, "(rephrase) start on the fact, without the frame"); if (m) out.push(m); }
  const ss = sentences(text);
  const by = ss.length ? ss[0].match(BATCH_BY) : null;
  const scene = text.match(BATCH_SCENE);
  if (scene) { const m = batchMatch("rule-scene_opener", "fiction", 3.0, text, scene[0], SCENE_WHY, "(rephrase) open on the scene, without the stock phrase"); if (m) out.push(m); }
  else if (by) { const m = batchMatch("rule-scene_opener", "fiction", 3.0, text, by[0], SCENE_WHY, "(rephrase) open on the scene, without the byline"); if (m) out.push(m); }
  let pos = 0;
  for (const sent of text.split(/(?<=[.!?…])\s+/)) {
    const start = text.indexOf(sent, pos);
    const core = sent.trim().replace(/[.?!…]+$/, "");
    if (start >= 0 && BATCH_RULE3.test(core)) out.push({ id: "rule3", category: "structural", start, end: start + sent.length, text: sent, weight: 3.0, why: RULE3_WHY, suggestion: "(rephrase) do not make the whole sentence a list of three" });
    pos = start >= 0 ? start + sent.length : pos + 1;
  }
  return out;
}
function detBatchRules(text) {
  const out = [];
  const ss = sentences(text);
  if (ss.length >= 8) {
    const short = ss.filter(s => words(s).length <= 6);
    if (short.length && short.length / ss.length >= 0.20) { const m = batchMatch("rule-staccato", "structural", 1.0, text, short[0],
      "Many very short sentences (at least 8 sentences, and at least a fifth have 6 words or fewer). Grade C.",
      "(rephrase) join some of the short sentences into one"); if (m) out.push(m); }
  }
  for (const sent of ss) {
    const cleaned = sent.replace(/\d:\d{2}/g, " ");
    if ((cleaned.match(/:/g) || []).length !== 1) continue;
    const parts = cleaned.split(":");
    const left = parts[0], right = parts.slice(1).join(":");
    if (!(words(left).length >= 4 && words(left).length <= 18 && words(right).length >= 8)) continue;
    if (BATCH_VERB.test(left) && BATCH_VERB.test(right) && !BATCH_LABEL.test(left)) {
      const m = batchMatch("rule-rhetorical_colon", "structural", 1.0, text, sent,
        "A sentence split by one colon, with a verb on both sides and a long right-hand part. Grade C.",
        "(rephrase) make it one sentence without the colon");
      if (m) { out.push(m); break; }
    }
  }
  const pivot = text.match(BATCH_PIVOT);
  if (pivot) { const m = batchMatch("rule-corrective_pivot", "phrasal", 3.0, text, pivot[0],
    "A corrective pivot (not ... at all but, or a didn't / not really ... just). Grade C.",
    "(rephrase) say the point once, without the correction"); if (m) out.push(m); }
  out.push(...detRestored(text));
  return out;
}

function runDetectors(checked) {
  const clean = prose(checked), matches = [], signals = [];
  const parts = [[detRhythm, clean], [detStructure, clean], [detRepetition, clean], [detSpecificity, clean], [detTechnical, checked], [detSyntax, clean], [detHuman, clean], [detDiversity, clean], [detBatchRules, clean]];
  for (const [fn, t] of parts) for (const item of fn(t)) (item.start === undefined ? signals : matches).push(item);
  return { matches, signals };
}

// ------------------------------------------------------------------ modes, auto mode, eras (modes.py, eras.py)
// Academic cues match modes.py: citations, science-list rate, one companion, threshold 6.
const SCIENCE = new Set(("hypothesis significant dataset regression correlation protein clinical experiment analysis observed measured treatment variable statistical median confidence coefficient genome gene species population variance randomized placebo cohort assay enzyme receptor antibody vaccine pathogen bacteria virus microbial salinity physiology metabolism genotype phenotype patients participants subjects methodology statistically cells cell study studies research results methods").split(" "));
const AC_BRACKET = U(/\[(?:\d{1,3})(?:\s*[,;–—\-]\s*\d{1,3})*\]/g);
const AC_ETAL = U(/\bet al\.?/gi);
const AC_YEAR = U(/\([A-Z][A-Za-z'`-]+(?:\s+et\s+al\.?)?(?:\s+(?:and|&)\s+[A-Z][A-Za-z'`-]+)?,\s*(?:19|20)\d{2}/g);
const AC_PVALUE = U(/\bp\s*[<=>]\s*\.?\d|\bp-?\s*values?\b/gi);
const AC_PERCENT = U(/\b\d+(?:\.\d+)?\s*(?:%|per\s*cent|percent\b)/gi);
const AC_UNIT = U(/\b\d+(?:\.\d+)?\s*(?:mg|kg|mm|cm|km|ml|μl|ul|μg|ug|hz|khz|°c|bp|kcal|ds)\b/gi);
const AC_WE = U(/\bwe\s+(?:found|find|measured|measure|propose|proposed|observed|observe|analysed|analyzed|analyse|analyze|examined|examine|compared|compare|tested|test|estimated|estimate|concluded|conclude|investigated|investigate|assessed|assess|evaluated|evaluate|demonstrated|demonstrate|showed|show|reported|report)\b/gi);
const AC_SECTION = U(/\b(?:introduction|methods|results|discussion|abstract)\b/gi);
const AC_HEDGE = U(/\b(?:suggests?|may|might|indicates?|appears?|likely)\b/gi);
function nmatch(re, text) { return (text.match(re) || []).length; }
function academicCounts(text) {
  const words = (text.match(/[A-Za-z']+/g) || []).map(w => w.toLowerCase());
  const section = new Set((text.match(AC_SECTION) || []).map(s => s.toLowerCase()));
  return {
    citation: nmatch(AC_BRACKET, text) + nmatch(AC_ETAL, text) + nmatch(AC_YEAR, text),
    number: nmatch(AC_PVALUE, text) + nmatch(AC_PERCENT, text) + nmatch(AC_UNIT, text),
    latinate: words.filter(w => SCIENCE.has(w)).length * 1000 / Math.max(words.length, 1),
    we: nmatch(AC_WE, text), section: section.size, hedge: nmatch(AC_HEDGE, text),
  };
}
function academicPoints(c) {
  let total = Math.min(6, c.citation * 3) + Math.min(6, Math.floor(c.latinate / 4));
  if (c.latinate >= 10 && (c.section >= 1 || c.hedge >= 2 || c.we >= 1 || c.number >= 1)) total += 4;
  return total;
}
function isAcademic(text) { return academicPoints(academicCounts(text)) >= 6; }
function academicAdjust(matches, signals, row) {
  if (!row || (row.participial_min == null && row.richness_min == null && !row.drop)) return { matches, signals };
  const drop = new Set(Array.isArray(row.drop) ? row.drop : row.drop ? [row.drop] : []);
  if (drop.size) matches = matches.filter(m => !drop.has(m.id));
  signals = signals.filter(s => !(s.id === "syn-participial-clauses" && row.participial_min != null && s.value < row.participial_min)
    && !(s.id === "div-rich-vocabulary" && row.richness_min != null && s.value < row.richness_min));
  return { matches, signals };
}
const MODE_RE = { terms: U(/\b(?:attached|please find|per our|stakeholders?|deadline|invoice|kpis?|quarterly|q[1-4]|customers?|shipment|proposal|budget|deliverables?)\b/gi), speech: U(/\b(?:said|asked|replied|whispered|shouted|murmured|muttered|answered|snapped|sighed)\b/gi), pron: U(/\b(?:he|she|they|him|her|his|hers)\b/gi), tag: U(/(?<!\w)#[A-Za-z]\w+/g), at: U(/(?<!\w)@\w{2,}/g) };
function detectMode(text, filename) {
  if (isAcademic(text)) return "academic";
  const count = (re) => (text.match(re) || []).length;
  const nWords = count(/[A-Za-z0-9'’-]+/g) || 1;
  const fences = Math.floor(count(/^\s*```/gm) / 2), commands = count(/^\s*(?:\$|>>>)\s+\S/gm), tables = count(/^\s*\|.*\|\s*$/gm), inline = count(/`[^`\n]+`/g);
  let docs = fences * 3 + commands * 2 + count(/^#{1,6}\s+\S/gm) * 1.5 + tables + inline * 0.7;
  if (filename && /\.(md|rst|adoc|txt\.md)$/i.test(filename)) docs += 1;
  const technical = fences >= 1 || inline >= 3 || tables >= 2 || commands >= 1;
  const terms = new Set((text.match(MODE_RE.terms) || []).map(s => s.toLowerCase()));
  const business = 3 * +/^\s*(?:dear|hi|hello|hey)\s+[A-Za-z]+[,!]?\s*$/im.test(text) + 3 * +/^\s*(?:best regards|kind regards|warm regards|regards|sincerely|best|thanks|thank you|cheers),?\s*$/im.test(text)
    + 3 * +/^\s*(?:subject|to|from|re|cc):\s+\S/im.test(text) + Math.min(terms.size, 4);
  const speech = count(MODE_RE.speech) + 0.5 * count(/^\s*["“][^\n]{3,}["”]/gm);
  const pronouns = count(MODE_RE.pron) / nWords;
  const fiction = pronouns >= 0.01 ? speech : 0;
  const social = count(MODE_RE.tag) + count(MODE_RE.at) + 0.5 * count(/[\u{1F300}-\u{1FAFF}☀-➿]/gu) + (nWords < 150 && (text.match(/!/g) || []).length >= 3 ? 2 : 0);
  const scores = { docs: technical ? docs : 0, business, fiction, social }, bar = { docs: 4, business: 4, fiction: 4, social: 3 };
  for (const m of ["docs", "business", "fiction", "social"]) if (scores[m] >= bar[m]) return m;
  return "general";
}

function resolveEra(value) {
  if (value === null || value === undefined || value === "") return null;
  if (ERAS.includes(value)) return value;
  const m = /^(\d{4})-(\d{2})(?:-(\d{2}))?$/.exec(String(value));
  if (!m || +m[2] < 1 || +m[2] > 12) throw new Error("unknown era " + value + ": use one of " + ERAS.join(", ") + " or a date like 2025-03");
  let era = null;
  for (const [name, y, mo] of ERA_STARTS) if (+m[1] > y || (+m[1] === y && +m[2] >= mo)) era = name;
  return era;
}
function eraFactor(markerEras, era) {
  if (!era || !markerEras || !markerEras.length || markerEras.includes(era)) return 1.0;
  const at = ERAS.indexOf(era);
  return markerEras.some(e => Math.abs(ERAS.indexOf(e) - at) === 1) ? 0.75 : 0.5;
}

// ------------------------------------------------------------------ score (scoring.py)
function accumulate(matches, words, signals, modeMult) {
  const scale = 1000 / Math.max(words, MIN_WORDS);
  const perCat = {}, perSrc = {}, seen = {};
  for (const m of [...matches].sort((a, b) => a.start - b.start)) {
    seen[m.id] = (seen[m.id] || 0) + 1;
    const mult = m.id.startsWith("det-") ? 1 : Math.min(1 + REPEAT_STEP * Math.max(seen[m.id] - REPEAT_FREE, 0), REPEAT_CAP);
    const v = m.weight * mult * scale;
    perCat[m.category] = (perCat[m.category] || 0) + v;
    perSrc[m.id] = (perSrc[m.id] || 0) + v;
  }
  for (const s of signals) { perCat[s.category] = (perCat[s.category] || 0) + s.weight * SIGNAL_UNIT; perSrc[s.id] = (perSrc[s.id] || 0) + s.weight * SIGNAL_UNIT; }
  return { perCat, perSrc };
}

function score(matches, words, signals) {
  if (!words) return { score: 0, categories: {}, density: 0, contributions: {} };
  const { perCat, perSrc } = accumulate(matches, words, signals);
  const positive = Object.values(perCat).filter(v => v > 0).length;
  const density = Math.max(fsum(Object.values(perCat)), 0);
  const bonus = 1 + DIVERSITY_STEP * Math.max(positive - 1, 0);
  const contributions = Object.fromEntries(Object.entries(perSrc).map(([k, v]) => [k, r2(v)]).filter(([, v]) => v !== 0).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])));
  return { score: Math.round(100 * (1 - Math.exp(-density * bonus / SATURATION))), categories: Object.fromEntries(Object.entries(perCat).map(([k, v]) => [k, r2(v)])), density: r2(density), contributions };
}

// opts: {mode, detectors, skipQuotes, disable, allow, era, categories, minWeight, shortTextWords, filename}; a string means just the mode
function analyze(text, data, compiled, opts) {
  if (typeof opts === "string" || opts === undefined || opts === null) opts = { mode: opts || "general", detectors: false };
  let mode = opts.mode || "general";
  const detected = mode === "auto";
  if (detected) mode = detectMode(text, opts.filename);
  const modeMult = data.modes[mode];
  if (!modeMult) throw new Error("unknown mode " + mode);
  const keep = opts.categories && opts.categories.length ? new Set(opts.categories) : null;
  const era = resolveEra(opts.era);
  const masked = maskExcluded(text, opts.skipQuotes || "block");
  const checked = fold(masked);
  let matches = findMatches(checked, compiled || compile(data.markers));
  // det-homoglyph findings on the un-folded masked text, exactly like Python's homoglyph_matches
  for (const [start, end] of mixedAlphabetSpans(masked)) {
    matches.push({
      id: HOMOGLYPH_ID, category: "format", start, end,
      text: masked.slice(start, end), weight: HOMOGLYPH_WEIGHT,
      why: HOMOGLYPH_WHY, suggestion: HOMOGLYPH_SUGGESTION,
    });
  }
  let signals = [];
  if (opts.detectors !== false) {
    const d = runDetectors(checked);
    matches = matches.concat(d.matches).sort((a, b) => a.start - b.start || (b.end - b.start) - (a.end - a.start));
    signals = d.signals;
  }
  matches.sort((a, b) => a.start - b.start || (b.end - b.start) - (a.end - a.start));
  const off = new Set(opts.disable || []);
  if (off.size) { matches = matches.filter(m => !off.has(m.id) && !off.has(m.category)); signals = signals.filter(s => !off.has(s.id) && !off.has(s.category)); }
  const allowed = phraseSpans(checked, opts.allow);
  if (allowed.length) matches = matches.filter(m => !allowed.some(([s, e]) => s <= m.start && m.end <= e));
  if (era) { const eras = data.eras || {}; matches = matches.map(m => ({ ...m, weight: m.weight * eraFactor(eras[m.id], era) })); }
  matches = matches.map(m => ({ ...m, weight: m.weight * (modeMult[m.category] ?? 1) }));
  signals = signals.map(s => ({ ...s, weight: s.weight * (modeMult[s.category] ?? 1) }));
  ({ matches, signals } = academicAdjust(matches, signals, modeMult));
  if (keep) { matches = matches.filter(m => keep.has(m.category)); signals = signals.filter(s => keep.has(s.category)); }
  const minWeight = opts.minWeight || 0;
  if (minWeight > 0) { matches = matches.filter(m => m.weight >= minWeight); signals = signals.filter(s => Math.abs(s.weight) >= minWeight); }
  const wordCount = (text.match(/[A-Za-z0-9'’-]+/g) || []).length;
  const s = score(matches, wordCount, signals);
  const limit = opts.shortTextWords || SHORT_TEXT_WORDS;
  const warnings = wordCount < limit ? ["Under " + limit + " words: the score is less reliable (whole-text signals need more text)."] : [];
  return { score: s.score, label: labelFor(s.score, mode, modeMult), words: wordCount, matches, signals, categories: s.categories, density: s.density,
           contributions: s.contributions, warnings, mode, modeDetected: detected, dictionaryVersion: data.dictionaryVersion || "" };
}

// ------------------------------------------------------------------ safe fixes (fixer.py)
function fixSafe(text) {
  const counts = {};
  const bump = (k, n) => { if (n) counts[k] = (counts[k] || 0) + n; };
  const stripUtm = url => url.replace(/(?<=[?&])utm_[A-Za-z0-9_]*=[^&#\s]*&?/g, "").replace(/[?&]+(?=#|$)/g, "");
  const fixProse = chunk => {
    let n = 0;
    chunk = chunk.replace(/[\u200b\u2060\ufeff\u00ad]/g, () => { n++; return ""; }); bump("invisible-characters", n); n = 0;
    chunk = chunk.replace(/[\u00a0\u202f]/g, () => { n++; return " "; }); bump("non-breaking-spaces", n);
    return chunk.replace(/https?:\/\/[^\s<>()[\]"']+/g, u => { const v = stripUtm(u); if (v !== u) bump("utm-parameters", 1); return v; });
  };
  const parts = text.split(/(```[\s\S]*?```|`[^`\n]+`)/);
  return { text: parts.map((p, i) => i % 2 ? p : fixProse(p)).join(""), changes: counts };
}

function matchCase(old, neu) {
  if (old === old.toUpperCase() && old !== old.toLowerCase() && old.length > 1) return neu.toUpperCase();
  return isUpper(old.slice(0, 1)) ? neu.slice(0, 1).toUpperCase() + neu.slice(1) : neu;
}
const URL_LIKE = U(/(?:https?:\/\/|www\.)\S+|\b[\w.-]+@[\w.-]+\b|\S*[/\\]\S*\.\w{1,5}\b/g), ARTICLE = U(/\b(a|an)(\s+)$/i), CONSONANT_SOUND = U(/^(?:use|usu|uni|uti|eu|one\b|once\b)/i);
function fixWords(text, matches, swaps) {
  const urls = [...text.matchAll(URL_LIKE)].map(u => [u.index, u.index + u[0].length]);
  const startRe = /(?:^|[.!?:]\s+|\n\s*(?:[#>*+-]+\s*|\d+[.)]\s*)?|^\s*(?:[#>*+-]+\s*)?)(?=\n?$)/;
  const safe = (start, end) => {
    if (urls.some(([a, b]) => a <= start && end <= b)) return false;
    const before = start ? text[start - 1] : "", after = end < text.length ? text[end] : "";
    if (before && "-/_@=#%<$\\".includes(before) || after && "-/_@=%>\\".includes(after)) return false;
    if (after === "." && /[\p{L}\p{N}]/u.test(text.slice(end + 1, end + 2))) return false;
    return !(isUpper(text[start]) && !startRe.test(text.slice(Math.max(0, start - 12), start)));
  };
  const edits = [], counts = {};
  for (const m of [...matches].sort((a, b) => a.start - b.start)) {
    const pair = swaps[m.id];
    if (!pair || m.text.toLowerCase() !== pair[0] || !safe(m.start, m.end)) continue;
    if (edits.length && m.start < edits[edits.length - 1][1]) continue;
    edits.push([m.start, m.end, matchCase(m.text, pair[1])]);
    counts["word:" + pair[0]] = (counts["word:" + pair[0]] || 0) + 1;
  }
  let out = text;
  for (const [start, end, neu] of edits.reverse()) {
    let before = out.slice(0, start);
    const art = ARTICLE.exec(before);
    if (art) {
      const want = "aeiou".includes(neu.slice(0, 1).toLowerCase()) && !CONSONANT_SOUND.test(neu) ? "an" : "a";
      if (art[1].toLowerCase() !== want) before = before.slice(0, art.index) + (isUpper(art[1][0]) ? want[0].toUpperCase() + want.slice(1) : want) + art[2];
    }
    out = before + neu + out.slice(end);
  }
  return { text: out, changes: counts };
}

// ------------------------------------------------------------------ anti-prompt (antiprompt.py)
const RULES = [
  ["fmt-bold-", "Do not use bold for emphasis or as labels at the start of list items."], ["fmt-numbered-bold", "Do not use bold for emphasis or as labels at the start of list items."],
  ["fmt-emoji", "Do not use emoji in headings or as bullets."], ["fmt-check-cross-rocket", "Do not use emoji in headings or as bullets."], ["fmt-keycap", "Do not use emoji in headings or as bullets."],
  ["fmt-spaced-em-dash", "Avoid em dashes; use commas, periods or parentheses."], ["fmt-unspaced-em-dash", "Avoid em dashes; use commas, periods or parentheses."],
  ["fmt-horizontal-rule", "Do not separate sections with horizontal rules."], ["fmt-title-case-line", "Write headings in sentence case, not Title Case."],
  ["str-key-takeaways", "Do not add a 'Key takeaways' or summary block."], ["str-conclusion-heading", "Do not add a 'Conclusion' section that repeats what was said."],
  ["str-bottom-line-label", "Do not add a 'Bottom line' label; end when the content ends."], ["str-closing-remember", "Do not end with a 'remember that...' moral."],
  ["str-paragraph-morals", "Do not end paragraphs with a sentence that restates the point."], ["str-connector-openers", "Do not open sentences with 'Moreover', 'Furthermore', 'Additionally'."],
  ["str-triads", "Do not default to lists of exactly three items."], ["rep-negative-parallelism", "Avoid 'not just X, but Y' constructions."],
  ["det-question-then-answer", "Do not ask a question and answer it in the next sentence."], ["rhy-sentence-length", "Vary sentence length; mix short and long sentences."],
  ["div-rich-vocabulary", "Repeat plain words where a person would; do not swap in a new synonym each time."], ["str-disclaimer-line", "Do not add disclaimers such as 'As an AI' or 'I hope this helps'."],
  ["ton-", "Keep the tone plain; no enthusiasm, apologies or reassurance phrases."],
];
function antiPrompt(report, limit) {
  limit = limit || 30;
  const seen = new Map();
  for (const m of [...report.matches].sort((a, b) => b.weight - a.weight)) {
    const t = m.text.toLowerCase().split(/\s+/).filter(Boolean).join(" ").replace(/^[ ,;:.-]+|[ ,;:.-]+$/g, "");
    if (t && ["lexical", "phrasal", "tonal", "fiction"].includes(m.category) && !m.id.startsWith("det-") && t.split(" ").length <= 5 && !seen.has(t)) seen.set(t, 1);
  }
  const all = [...seen.keys()];
  const wordsList = all.filter(w => !all.some(o => w !== o && o.includes(w))).slice(0, limit);
  const lines = [];
  if (wordsList.length) lines.push("Do not use these words and phrases: " + wordsList.map(w => "'" + w + "'").join(", ") + ".");
  const rules = new Set();
  for (const found of [...report.matches.map(m => m.id), ...report.signals.filter(s => s.weight > 0).map(s => s.id)])
    for (const [key, rule] of RULES) if (found === key || (key.endsWith("-") && found.startsWith(key))) { rules.add(rule); break; }
  lines.push(...rules);
  return lines.length ? ["Write like a person, not a template.", ...lines].join("\n") : "";
}

// ------------------------------------------------------------------ commit messages (commitmsg.py)
function commitMask(text) {
  const lines = text.split("\n");
  const first = lines.find(l => l.trim() && !l.startsWith("#")) || "";
  if (/^(?:Merge |Revert "|fixup! |squash! |amend! )/.test(first)) return lines.map(spaces).join("\n");
  let cut = lines.findIndex(l => /^# -+ >8 -+$/.test(l)); if (cut < 0) cut = lines.length;
  const out = lines.map((l, i) => i >= cut || l.startsWith("#") ? spaces(l) : l);
  let end = -1; out.forEach((l, i) => { if (l.trim()) end = i; });
  let start = end; while (start >= 0 && out[start].trim()) start--;
  const block = out.slice(start + 1, end + 1);
  if (start >= 0 && block.length && block.every(l => /^(?:[A-Za-z][A-Za-z-]*:\s+\S|(?:Fixes|Closes|Resolves|Refs?)\s+\S*#\d+)/.test(l)))
    for (let i = start + 1; i <= end; i++) out[i] = spaces(out[i]);
  return out.join("\n");
}

// ------------------------------------------------------------------ comments and docstrings of source files (comments.py; approximate for Python)
const C_LIKE = { line: ["//"], block: ["/*", "*/"], quotes: "\"'`" };
const LANGS = { js: C_LIKE, jsx: C_LIKE, ts: C_LIKE, tsx: C_LIKE, mjs: C_LIKE, go: C_LIKE, java: C_LIKE, kt: C_LIKE, swift: C_LIKE, c: C_LIKE, h: C_LIKE, cpp: C_LIKE, hpp: C_LIKE, cs: C_LIKE, rs: C_LIKE, scala: C_LIKE,
  php: { line: ["//", "#"], block: ["/*", "*/"], quotes: "\"'" }, sh: { line: ["#"], block: null, quotes: "\"'" }, bash: { line: ["#"], block: null, quotes: "\"'" }, rb: { line: ["#"], block: null, quotes: "\"'" }, py: "python" };
const LEGAL = /copyright|licen[sc]e|spdx|all rights reserved|permission is hereby granted/i;
const TOOL = /^\s*(?:noqa|type:|pylint:|pragma|fmt:|isort:|eslint-|prettier-|ts-|@ts-|#!|-\*-)/i;

function scanComments(src, lang) {
  const spans = []; let i = 0; const n = src.length;
  while (i < n) {
    const ch = src[i];
    if (lang.quotes.includes(ch)) {
      let j = i + 1;
      while (j < n && src[j] !== ch && !(src[j] === "\n" && ch !== "`")) j += src[j] === "\\" ? 2 : 1;
      i = j + 1; continue;
    }
    const mark = lang.line.find(m => src.startsWith(m, i));
    if (mark && !(mark === "#" && src.startsWith("#!", i) && i === 0)) {
      let end = src.indexOf("\n", i); if (end < 0) end = n;
      if (!TOOL.test(src.slice(i + mark.length, end))) spans.push([i + mark.length, end]);
      i = end; continue;
    }
    if (lang.block && src.startsWith(lang.block[0], i)) {
      let end = src.indexOf(lang.block[1], i + lang.block[0].length); if (end < 0) end = n;
      spans.push([i + lang.block[0].length, end]); i = end + lang.block[1].length; continue;
    }
    i++;
  }
  return spans;
}
function scanPython(src) {
  const spans = []; let i = 0; const n = src.length; let firstCode = true;
  const lineStart = p => src.lastIndexOf("\n", p - 1) + 1;
  while (i < n) {
    const ch = src[i];
    if (ch === "#") {
      let end = src.indexOf("\n", i); if (end < 0) end = n;
      let s = i; while (src[s] === "#") s++;
      if (!TOOL.test(src.slice(s, end))) spans.push([s, end]);
      i = end; continue;
    }
    const prefix = /^[rRuUbBfF]{0,2}(?='''|"""|'|")/.exec(src.slice(i, i + 3));
    if (prefix !== null && (i === 0 || !/[\p{L}\p{N}_]/u.test(src[i - 1]))) {
      const q0 = i + prefix[0].length, triple = src.startsWith(src[q0].repeat(3), q0), q = triple ? src[q0].repeat(3) : src[q0];
      let j = q0 + q.length;
      while (j < n && !src.startsWith(q, j) && (triple || src[j] !== "\n")) j += src[j] === "\\" ? 2 : 1;
      const onOwnLine = !src.slice(lineStart(i), i).trim();
      const prevLine = src.slice(0, lineStart(i)).split("\n").filter(l => l.trim() && !l.trim().startsWith("#")).pop() || "";
      const afterDef = prevLine.trimEnd().endsWith(":") && !/^\s*(?:if|elif|else|for|while|try|except|finally|with|match|case)\b/.test(prevLine);
      if (onOwnLine && (firstCode || afterDef)) spans.push([q0 + q.length, j]);
      firstCode = false; i = j + q.length; continue;
    }
    if (!/\s/.test(ch)) firstCode = false;
    i++;
  }
  return spans;
}
function dropLegalHeader(src, spans) {
  const groups = [];
  spans.forEach((span, k) => {
    if (groups.broken) return;
    const between = k ? src.slice(spans[k - 1][1], span[0]) : src.slice(0, span[0]);
    if (between.replace(/[ \t\r\n#/*"'!-]/g, "")) { groups.broken = true; return; }
    if (k && groups.length && ((between.match(/\n/g) || []).length > 1 || /["']/.test(between) || between.includes("*/"))) groups.push([span]);
    else if (groups.length) groups[groups.length - 1].push(span);
    else groups.push([span]);
  });
  const drop = new Set();
  for (const g of groups) if (g.some(([a, b]) => LEGAL.test(src.slice(a, b)))) g.forEach(s => drop.add(s));
  return spans.filter(s => !drop.has(s));
}
// keeps comment/docstring text, blanks everything else; same length, same newlines
function extractComments(src, ext) {
  ext = String(ext || "").replace(/^\./, "").toLowerCase();
  const lang = LANGS[ext];
  if (!lang) return src;
  let spans = lang === "python" ? scanPython(src) : scanComments(src, lang);
  spans = dropLegalHeader(src, spans.sort((a, b) => a[0] - b[0]));
  const res = src.replace(/[^\n]/g, " ").split(""); // UTF-16 units, so offsets match the page text
  for (const [s, e] of spans) for (let k = s; k < e; k++) res[k] = src[k];
  return res.join("").replace(/^(\s*)[*/]+(?=\s|$)/gm, (m, ws) => ws + " ".repeat(m.length - ws.length));
}

// ------------------------------------------------------------------ comparing two versions (cli.py diff)
function tally(r) {
  const c = {};
  for (const m of r.matches) {
    const key = ["lexical", "phrasal", "tonal", "fiction"].includes(m.category) && m.text.length <= 40 ? m.text.trim().toLowerCase() : m.id;
    c[key] = (c[key] || 0) + 1;
  }
  return c;
}
function minus(a, b) { const o = {}; for (const k in a) { const d = a[k] - (b[k] || 0); if (d > 0) o[k] = d; } return o; }
function compare(oldR, newR) {
  const a = tally(oldR), b = tally(newR);
  const so = new Set(oldR.signals.filter(s => s.weight > 0).map(s => s.id)), sn = new Set(newR.signals.filter(s => s.weight > 0).map(s => s.id));
  return { removed: minus(a, b), added: minus(b, a), signalsRemoved: [...so].filter(x => !sn.has(x)).sort(), signalsAdded: [...sn].filter(x => !so.has(x)).sort() };
}

if (typeof module !== "undefined") module.exports = { analyze, compile, findMatches, maskExcluded, labelFor, detectMode, resolveEra, fixSafe, fixWords, antiPrompt, commitMask, extractComments, compare, prose, fold, mixedAlphabetSpans, HOMOGLYPH_ID, HOMOGLYPH_WEIGHT, CATEGORIES, ERAS };
