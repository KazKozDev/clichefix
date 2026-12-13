// Frozen batch-1 logistic score. Weights, intercept and cut come from data/logistic.json
// (embedded as data.logistic). The 0-100 hand score is left as it is.
function logisticValue(categories, contributions, record) {
  let total = Number(record.intercept);
  const cats = categories || {};
  const contrib = contributions || {};
  for (const name of Object.keys(record.weights)) {
    const weight = Number(record.weights[name]);
    const feature = name.startsWith("category/")
      ? Number(cats[name.slice(name.indexOf("/") + 1)] || 0)
      : Number(contrib[name] || 0);
    total += weight * feature;
  }
  return total;
}

function logisticFlag(value, threshold) {
  return value > Number(threshold);
}

function logisticLine(categories, contributions, record) {
  const value = logisticValue(categories, contributions, record);
  const cut = Number(record.threshold);
  const flagged = logisticFlag(value, cut);
  const num = (v) => Number(v).toFixed(4);
  const text = "Alternative score (logistic): " + num(value) + ", "
    + (flagged ? "flagged" : "not flagged") + " at cut " + num(cut) + ".";
  const note = "Frozen batch-1 model over the same features; it does not change the main score.";
  return { value, cut, flagged, text, note };
}

if (typeof module !== "undefined") module.exports = { logisticValue, logisticFlag, logisticLine };
