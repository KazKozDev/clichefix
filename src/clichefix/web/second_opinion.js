// Second opinion (Binoculars) for the clichefix page. Runs without the engine:
// it only reads the textarea and appends its own line to the result view.
// Included by export_web.py as its own <script> block; CSP allows
// connect-src http://127.0.0.1:* so it can reach the local helper only.
"use strict";

/* Pure part (tested under node): no document, no fetch. */

function parseHelperFragment(hash) {
  // "#so=TOKEN&port=1234" -> {token, port} | null
  if (typeof hash !== "string" || hash.charAt(0) !== "#") return null;
  const out = {};
  for (const part of hash.slice(1).split("&")) {
    const i = part.indexOf("=");
    if (i > 0) out[part.slice(0, i)] = decodeURIComponent(part.slice(i + 1));
  }
  const port = parseInt(out.port, 10);
  if (!out.so || !port || port < 1 || port > 65535) return null;
  return { token: out.so, port: port };
}

function helperBase(port) {
  return "http://127.0.0.1:" + port;
}

function statusUrl(port) {
  return helperBase(port) + "/status";
}

function binocularsUrl(port) {
  return helperBase(port) + "/binoculars";
}

function downloadUrl(port) {
  return helperBase(port) + "/download";
}

function authHeader(token) {
  return { "Authorization": "Bearer " + token };
}

// Panel state from what /status said. One of:
// "off" (page without helper), "no-helper" (helper unreachable),
// "no-models" (helper up, models missing), "downloading", "ready".
function panelState(info) {
  if (!info || !info.helper) return "off";
  if (!info.up) return "no-helper";
  if (info.downloading) return "downloading";
  if (info.present) return "ready";
  return "no-models";
}

function gb(bytes) {
  if (bytes === null || bytes === undefined) return null;
  return (bytes / 1073741824).toFixed(1);
}

// Plain-words meaning of a Binoculars number, mirroring the CLI wording.
function meaningFor(score) {
  return "Binoculars " + score.toFixed(2) + " — lower means more predictable, " +
    "more model-like; not part of the score.";
}

function verdictText(minWords, words) {
  if (words < minWords) {
    return "Under " + minWords + " words: the number would be too noisy, skipped.";
  }
  return "";
}

if (typeof module !== "undefined") {
  module.exports = { parseHelperFragment, helperBase, statusUrl, binocularsUrl, downloadUrl, authHeader, panelState, gb, meaningFor, verdictText, MIN_WORDS: 100 };
}

/* Page part: runs only in the browser. Never touches the engine. */

if (typeof document !== "undefined") (function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const frag = parseHelperFragment(window.location.hash || "");
  let helper = frag;          // {token, port} | null
  let status = { helper: !!frag, up: false, present: false, downloading: false, progress: null, totalBytes: null, error: null, ready: false };
  let enabled = false;        // the switch; off by default
  let inflight = null;        // AbortController for the current /binoculars call

  function tellBinoculars(value, owned) {
    if (window.clichefixSetBinoculars) window.clichefixSetBinoculars(value, owned);
  }

  function setLine(html) {
    let el = $("so-line");
    if (!html) { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement("span");
      el.id = "so-line";
      el.className = "sum";
      const meta = $("meta");
      meta.parentNode.insertBefore(el, meta.nextSibling);
    }
    el.innerHTML = html;
  }

  function panelHtml() {
    return '<div class="full" id="so-panel"><h2 style="margin-top:14px">Second opinion (Binoculars)</h2>' +
      '<p class="hint" id="so-status">Checking the local helper…</p>' +
      '<div class="meter" id="so-meter" hidden><i id="so-bar"></i></div>' +
      '<p><button class="btn" id="so-download" type="button" hidden></button> ' +
      '<label class="row" style="display:inline-flex"><input type="checkbox" id="so-switch" disabled> Show it next to the score</label></p>' +
      '<p class="hint">Runs two language models on this computer through a helper started by start-clichefix.sh. ' +
      'Nothing leaves 127.0.0.1. The score never changes; this number is only shown next to it.</p></div>';
  }

  function ensurePanel() {
    const host = document.querySelector("#d-settings .set");
    if (!host || $("so-panel")) return;
    const div = document.createElement("div");
    div.innerHTML = panelHtml();
    host.appendChild(div.firstChild);
    $("so-switch").addEventListener("change", e => { enabled = e.target.checked; refreshLine(); });
    $("so-download").addEventListener("click", startDownload);
  }

  function refreshPanel() {
    const st = $("so-status"), sw = $("so-switch"), dl = $("so-download");
    if (!st) return;
    if (!helper) {
      st.textContent = "The page was opened without the helper, so this stays off. Run ./start-clichefix.sh to enable it.";
      sw.disabled = true; enabled = false; sw.checked = false; dl.hidden = true; $("so-meter").hidden = true;
    } else if (!status.up) {
      st.textContent = "The local helper is not answering" + (status.error ? ": " + status.error : ".") + " Start it with ./start-clichefix.sh and reload the page.";
      sw.disabled = true; enabled = false; sw.checked = false; dl.hidden = true; $("so-meter").hidden = true;
    } else if (status.downloading) {
      const pct = status.progress === null ? "…" : Math.round(status.progress * 100) + "%";
      st.textContent = "Downloading the models… " + pct;
      $("so-meter").hidden = false;
      if (status.progress !== null) $("so-bar").style.width = (status.progress * 100) + "%";
      sw.disabled = true; enabled = false; sw.checked = false; dl.hidden = true;
    } else if (status.present) {
      st.textContent = "Models are on this computer and ready.";
      sw.disabled = false; dl.hidden = true; $("so-meter").hidden = true;
    } else {
      const n = gb(status.totalBytes);
      st.textContent = "The models are not downloaded yet." + (status.error ? " " + status.error : "");
      dl.hidden = false;
      dl.textContent = "Download models" + (n === null ? "" : " (about " + n + " GB)");
      sw.disabled = true; enabled = false; sw.checked = false; $("so-meter").hidden = true;
    }
    refreshLine();
  }

  function refreshLine() {
    if (!enabled || !status.present) { setLine(null); tellBinoculars(null, $("in").value); return; }
    const text = $("in").value;
    const words = text.trim().split(/\s+/).filter(Boolean).length;
    if (!text.trim()) { setLine(null); tellBinoculars(null, text); return; }
    if (words < 100) { setLine("<span class='hint'>Second opinion: under 100 words, skipped (too noisy).</span>"); tellBinoculars(null, text); return; }
    setLine("<span class='hint'>Second opinion: computing…</span>");
    if (inflight) inflight.abort();
    const ctl = new AbortController();
    inflight = ctl;
    fetch(binocularsUrl(helper.port), { method: "POST", body: text, signal: ctl.signal, headers: authHeader(helper.token) })
      .then(r => r.json().then(j => ({ ok: r.ok, j: j })).catch(() => ({ ok: false, j: null })))
      .then(({ ok, j }) => {
        if (ctl.signal.aborted || $("in").value !== text) return;
        if (ok && j && typeof j.score === "number") {
          setLine("<span class='hint'>Second opinion: " + esc(meaningFor(j.score)) + "</span>");
          tellBinoculars(j.score, text);
        } else {
          setLine("<span class='hint'>Second opinion unavailable" + (j && j.error ? ": " + esc(j.error) : ".") + "</span>");
          tellBinoculars(null, text);
        }
      })
      .catch(e => { if (e && e.name !== "AbortError") { setLine("<span class='hint'>Second opinion: the helper did not answer.</span>"); tellBinoculars(null, text); } });
  }

  function pollStatus(then) {
    if (!helper) { status.up = false; refreshPanel(); if (then) then(); return; }
    fetch(statusUrl(helper.port), { headers: authHeader(helper.token) })
      .then(r => { if (!r.ok) throw new Error("http " + r.status); return r.json(); })
      .then(j => {
        status = {
          helper: true, up: true, present: !!j.present, downloading: !!j.downloading,
          progress: (typeof j.progress === "number" ? j.progress : null),
          totalBytes: (typeof j.total_bytes === "number" ? j.total_bytes : null),
          error: j.error || null, ready: !!j.ready
        };
        refreshPanel(); if (then) then();
        if (status.downloading) setTimeout(() => pollStatus(), 2000);
      })
      .catch(() => { status.up = false; status.error = null; refreshPanel(); if (then) then(); });
  }

  function startDownload() {
    if (!helper) return;
    fetch(downloadUrl(helper.port), { method: "POST", headers: authHeader(helper.token) })
      .then(() => pollStatus())
      .catch(() => { status.up = false; refreshPanel(); });
  }

  let observed = false, rT = null;
  function observe() {
    if (observed) return;
    observed = true;
    const out = $("out");
    if (!out || !window.MutationObserver) return;
    // The engine re-renders #out on every keystroke; refresh the number after it settles.
    new MutationObserver(() => {
      if (!enabled || !status.present) return;
      clearTimeout(rT);
      rT = setTimeout(refreshLine, 600);
    }).observe(out, { childList: true, subtree: true });
  }

  ensurePanel();
  observe();
  pollStatus();
})();
