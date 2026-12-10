// clichefix engine for the browser: the dictionary matcher and the score formula, ported from the Python package.
// Same results as `clichefix check --no-detectors` (general/business/fiction/social/docs modes); the whole-text
// detectors, eras and the config file are not part of the page. Runs offline; nothing is sent anywhere.
"use strict";

const SATURATION = 35, MIN_WORDS = 500, DIVERSITY_STEP = 0.1, REPEAT_FREE = 2, REPEAT_STEP = 0.15, REPEAT_CAP = 2.0;
const SHORT_TEXT_WORDS = 150;

function labelFor(score) { return score < 15 ? "clean" : score < 40 ? "light" : score < 70 ? "noticeable" : "strong"; }

function blank(s) { return s.replace(/[^\n]/g, " "); }

function maskExcluded(text) {
  const pats = [/```[\s\S]*?```/g, /<!--\s*clichefix:\s*off\s*-->[\s\S]*?<!--\s*clichefix:\s*on\s*-->/gi,
                /`[^`\n]+`/g, /^.*clichefix:\s*ignore-next(?![\w-]).*(?:\n.*)?/gim,
                /^.*clichefix:\s*ignore(?![\w-]).*$/gim, /^[ \t]*>.*$/gm];
  for (const p of pats) text = text.replace(p, blank);
  return text;
}

function escapeRe(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }

// markers arrive with a ready JS pattern (`js`) built by the exporter; `ex` lists legitimate contexts
function compile(markers) {
  const out = [];
  for (const m of markers) {
    try {
      out.push({
        m, re: new RegExp(m.js, m.cs ? "gmu" : "gimu"),
        ex: (m.exclude || []).map(p => new RegExp("(?<![\\p{L}\\p{N}_])" + p.trim().split(/\s+/).map(escapeRe).join("\\s+") + "(?![\\p{L}\\p{N}_])", "giu")),
      });
    } catch (e) { /* a pattern this browser cannot compile is skipped, never fatal */ }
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

function score(matches, words, modeMult) {
  if (!words) return { score: 0, categories: {}, density: 0, contributions: {} };
  const scale = 1000 / Math.max(words, MIN_WORDS);
  const perCat = {}, perSrc = {}, seen = {};
  for (const m of [...matches].sort((a, b) => a.start - b.start)) {
    seen[m.id] = (seen[m.id] || 0) + 1;
    const mult = Math.min(1 + REPEAT_STEP * Math.max(seen[m.id] - REPEAT_FREE, 0), REPEAT_CAP);
    const v = m.weight * (modeMult[m.category] ?? 1) * mult * scale;
    perCat[m.category] = (perCat[m.category] || 0) + v;
    perSrc[m.id] = (perSrc[m.id] || 0) + v;
  }
  const positive = Object.values(perCat).filter(v => v > 0).length;
  const density = Math.max(Object.values(perCat).reduce((a, b) => a + b, 0), 0);
  const bonus = 1 + DIVERSITY_STEP * Math.max(positive - 1, 0);
  return { score: Math.round(100 * (1 - Math.exp(-density * bonus / SATURATION))), categories: perCat, density, contributions: perSrc };
}

function analyze(text, data, compiled, mode) {
  const modeMult = data.modes[mode || "general"];
  if (!modeMult) throw new Error("unknown mode " + mode);
  const words = (text.match(/[A-Za-z0-9'’-]+/g) || []).length;
  const matches = findMatches(maskExcluded(text), compiled || compile(data.markers))
    .map(m => ({ ...m, weight: m.weight * (modeMult[m.category] ?? 1) }));
  // weights are already mode-scaled above; score() must not scale twice
  const unit = Object.fromEntries(Object.keys(modeMult).map(k => [k, 1]));
  const s = score(matches, words, unit);
  const warnings = words < SHORT_TEXT_WORDS ? ["Under " + SHORT_TEXT_WORDS + " words: the score is less reliable."] : [];
  return { score: s.score, label: labelFor(s.score), words, matches, categories: s.categories, density: s.density, contributions: s.contributions, warnings };
}

if (typeof module !== "undefined") module.exports = { analyze, compile, findMatches, maskExcluded, labelFor };
