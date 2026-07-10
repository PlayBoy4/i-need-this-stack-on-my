"use strict";

const SECTION_NAMES = [
  "THESIS",
  "ENTRY",
  "EXECUTION",
  "RISK",
  "GRADE",
  "LESSONS",
  "MEMORY UPDATE",
];

const DEFAULT_WEIGHTS = Object.freeze({
  thesisSpecificity: 18,
  evidence: 14,
  entryAlignment: 18,
  riskDefinition: 18,
  executionDiscipline: 18,
  learningLoop: 14,
});

const BULLISH_TERMS = [
  "bull",
  "bullish",
  "long",
  "breakout",
  "upside",
  "calls",
  "call",
  "support hold",
  "bounce",
  "higher",
];

const BEARISH_TERMS = [
  "bear",
  "bearish",
  "short",
  "breakdown",
  "downside",
  "puts",
  "put",
  "resistance reject",
  "reject",
  "lower",
];

const RISK_TERMS = [
  "stop",
  "invalid",
  "invalidation",
  "risk",
  "max loss",
  "size",
  "sizing",
  "cut",
  "exit",
  "below",
  "above",
];

const EVIDENCE_TERMS = [
  "because",
  "due to",
  "confirmed",
  "volume",
  "trend",
  "level",
  "support",
  "resistance",
  "vwap",
  "ema",
  "rsi",
  "catalyst",
  "news",
  "data",
  "setup",
];

function normalizeText(value) {
  return String(value || "").replace(/\s+/g, " ").trim();
}

function textIncludesAny(text, terms) {
  const normalized = normalizeText(text).toLowerCase();
  return terms.some((term) => normalized.includes(term));
}

function hasNumber(value) {
  return /(?:\$?\d+(?:\.\d+)?%?|\d+:\d+)/.test(String(value || ""));
}

function directionFromText(value) {
  const text = normalizeText(value).toLowerCase();
  const bullish = BULLISH_TERMS.filter((term) => text.includes(term)).length;
  const bearish = BEARISH_TERMS.filter((term) => text.includes(term)).length;

  if (bullish > bearish) return "bullish";
  if (bearish > bullish) return "bearish";
  return "unknown";
}

function parseTradeReviewText(text) {
  const raw = String(text || "");
  const sections = {};
  const sectionPattern = new RegExp(
    `(?:^|\\n)\\s*(${SECTION_NAMES.map(escapeRegExp).join("|")})\\s*:\\s*`,
    "gi",
  );

  const matches = Array.from(raw.matchAll(sectionPattern));
  if (!matches.length) {
    return { notes: normalizeText(raw) };
  }

  for (let index = 0; index < matches.length; index += 1) {
    const match = matches[index];
    const name = match[1].toLowerCase().replace(/\s+/g, "_");
    const start = match.index + match[0].length;
    const end = index + 1 < matches.length ? matches[index + 1].index : raw.length;
    sections[name] = normalizeText(raw.slice(start, end));
  }

  return sections;
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function normalizeInput(input) {
  if (typeof input === "string") {
    return parseTradeReviewText(input);
  }

  if (!input || typeof input !== "object") {
    return {};
  }

  return {
    thesis: normalizeText(input.thesis),
    entry: normalizeText(input.entry),
    execution: normalizeText(input.execution),
    risk: normalizeText(input.risk),
    grade: normalizeText(input.grade),
    lessons: normalizeText(input.lessons),
    memory_update: normalizeText(input.memory_update || input.memoryUpdate),
    notes: normalizeText(input.notes),
  };
}

function scoreDimension({ name, ok, partial, weight, reason }) {
  let score = 0;
  if (ok) score = weight;
  else if (partial) score = Math.round(weight * 0.5);

  return {
    name,
    score,
    max_score: weight,
    status: ok ? "pass" : partial ? "partial" : "fail",
    reason,
  };
}

function evaluateThesisSpecificity(data, weights) {
  const thesis = data.thesis || data.notes || "";
  const hasDirection = directionFromText(thesis) !== "unknown";
  const hasLevelOrTime = hasNumber(thesis);
  const hasSubstance = thesis.length >= 35;

  return scoreDimension({
    name: "thesis_specificity",
    ok: hasDirection && hasLevelOrTime && hasSubstance,
    partial: (hasDirection && hasSubstance) || (hasLevelOrTime && hasSubstance),
    weight: weights.thesisSpecificity,
    reason: hasSubstance
      ? "Thesis has usable narrative detail."
      : "Thesis is missing or too vague to audit.",
  });
}

function evaluateEvidence(data, weights) {
  const thesis = data.thesis || data.notes || "";
  const evidenceCount = EVIDENCE_TERMS.filter((term) => thesis.toLowerCase().includes(term)).length;
  const ok = evidenceCount >= 2;

  return scoreDimension({
    name: "evidence",
    ok,
    partial: evidenceCount === 1,
    weight: weights.evidence,
    reason: ok
      ? "Thesis cites multiple evidence anchors."
      : evidenceCount === 1
        ? "Thesis has one evidence anchor but needs confirmation."
        : "Thesis does not state why the trade should work.",
  });
}

function evaluateEntryAlignment(data, weights) {
  const thesisDirection = directionFromText(data.thesis || data.notes || "");
  const entryDirection = directionFromText(data.entry || "");
  const hasEntry = Boolean(data.entry);
  const aligned = thesisDirection !== "unknown" && entryDirection !== "unknown" && thesisDirection === entryDirection;

  return scoreDimension({
    name: "entry_alignment",
    ok: aligned,
    partial: hasEntry && (thesisDirection === "unknown" || entryDirection === "unknown"),
    weight: weights.entryAlignment,
    reason: aligned
      ? "Entry direction matches thesis direction."
      : hasEntry
        ? "Entry exists but direction cannot be cleanly matched to thesis."
        : "Entry is missing.",
  });
}

function evaluateRiskDefinition(data, weights) {
  const risk = data.risk || "";
  const hasRiskTerm = textIncludesAny(risk, RISK_TERMS);
  const hasConcreteLevel = hasNumber(risk);

  return scoreDimension({
    name: "risk_definition",
    ok: hasRiskTerm && hasConcreteLevel,
    partial: hasRiskTerm || hasConcreteLevel,
    weight: weights.riskDefinition,
    reason: hasRiskTerm && hasConcreteLevel
      ? "Risk includes an invalidation or exit reference with a concrete level."
      : "Risk needs a clear invalidation condition and concrete level.",
  });
}

function evaluateExecutionDiscipline(data, weights) {
  const execution = data.execution || "";
  const driftTerms = ["chased", "late", "averaged down", "ignored", "revenge", "overtraded", "hesitated"];
  const disciplineTerms = ["followed", "waited", "confirmed", "respected", "trimmed", "scaled", "held plan"];
  const hasExecution = execution.length >= 15;
  const hasDrift = textIncludesAny(execution, driftTerms);
  const hasDiscipline = textIncludesAny(execution, disciplineTerms);

  return scoreDimension({
    name: "execution_discipline",
    ok: hasExecution && hasDiscipline && !hasDrift,
    partial: hasExecution && !hasDrift,
    weight: weights.executionDiscipline,
    reason: hasDrift
      ? "Execution text indicates drift from plan."
      : hasExecution
        ? "Execution was described without obvious discipline violation."
        : "Execution section is missing or too thin.",
  });
}

function evaluateLearningLoop(data, weights) {
  const lessons = `${data.lessons || ""} ${data.memory_update || ""}`.trim();
  const hasLesson = lessons.length >= 20;
  const hasAction = textIncludesAny(lessons, ["next", "avoid", "remember", "rule", "adjust", "improve", "never", "always"]);

  return scoreDimension({
    name: "learning_loop",
    ok: hasLesson && hasAction,
    partial: hasLesson,
    weight: weights.learningLoop,
    reason: hasLesson && hasAction
      ? "Review includes an actionable learning loop."
      : "Lessons need a concrete rule or next adjustment.",
  });
}

function findContradictions(data) {
  const flags = [];
  const thesisDirection = directionFromText(data.thesis || data.notes || "");
  const entryDirection = directionFromText(data.entry || "");
  const executionDirection = directionFromText(data.execution || "");

  if (thesisDirection !== "unknown" && entryDirection !== "unknown" && thesisDirection !== entryDirection) {
    flags.push({
      code: "ENTRY_CONTRADICTS_THESIS",
      severity: "high",
      message: `Thesis is ${thesisDirection}, but entry reads ${entryDirection}.`,
    });
  }

  if (thesisDirection !== "unknown" && executionDirection !== "unknown" && thesisDirection !== executionDirection) {
    flags.push({
      code: "EXECUTION_CONTRADICTS_THESIS",
      severity: "medium",
      message: `Execution reads ${executionDirection}, which conflicts with a ${thesisDirection} thesis.`,
    });
  }

  if (data.thesis && !data.risk) {
    flags.push({
      code: "NO_RISK_FOR_THESIS",
      severity: "high",
      message: "A thesis exists, but no risk section defines invalidation.",
    });
  }

  if (!data.thesis && data.entry) {
    flags.push({
      code: "ENTRY_WITHOUT_THESIS",
      severity: "high",
      message: "Entry exists without a stated thesis.",
    });
  }

  return flags;
}

function verdictFromScore(score, flags) {
  if (flags.some((flag) => flag.severity === "high") && score < 75) {
    return "broken";
  }
  if (score >= 82) return "intact";
  if (score >= 62) return "weak";
  return "broken";
}

function buildRecommendations(dimensions, flags) {
  const recommendations = [];

  for (const dimension of dimensions) {
    if (dimension.status === "fail") {
      recommendations.push(`Fix ${dimension.name.replace(/_/g, " ")}: ${dimension.reason}`);
    }
  }

  for (const flag of flags) {
    if (flag.severity === "high") {
      recommendations.push(flag.message);
    }
  }

  if (!recommendations.length) {
    recommendations.push("Thesis is auditable. Keep logging the thesis, entry, risk, execution, lesson, and memory update together.");
  }

  return recommendations;
}

function analyzeThesisIntegrity(input, options = {}) {
  const data = normalizeInput(input);
  const weights = { ...DEFAULT_WEIGHTS, ...(options.weights || {}) };
  const dimensions = [
    evaluateThesisSpecificity(data, weights),
    evaluateEvidence(data, weights),
    evaluateEntryAlignment(data, weights),
    evaluateRiskDefinition(data, weights),
    evaluateExecutionDiscipline(data, weights),
    evaluateLearningLoop(data, weights),
  ];
  const score = dimensions.reduce((sum, dimension) => sum + dimension.score, 0);
  const maxScore = dimensions.reduce((sum, dimension) => sum + dimension.max_score, 0);
  const normalizedScore = Math.round((score / Math.max(maxScore, 1)) * 100);
  const flags = findContradictions(data);
  const verdict = verdictFromScore(normalizedScore, flags);

  return {
    ok: verdict !== "broken",
    engine: "thesis_integrity",
    version: "0.1.0",
    verdict,
    score: normalizedScore,
    max_score: 100,
    directions: {
      thesis: directionFromText(data.thesis || data.notes || ""),
      entry: directionFromText(data.entry || ""),
      execution: directionFromText(data.execution || ""),
    },
    dimensions,
    flags,
    recommendations: buildRecommendations(dimensions, flags),
    normalized_input: data,
  };
}

class ThesisIntegrityEngine {
  constructor(options = {}) {
    this.options = options;
  }

  analyze(input, options = {}) {
    return analyzeThesisIntegrity(input, { ...this.options, ...options });
  }

  parse(text) {
    return parseTradeReviewText(text);
  }
}

function createThesisIntegrityEngine(options = {}) {
  return new ThesisIntegrityEngine(options);
}

module.exports = {
  ThesisIntegrityEngine,
  analyzeThesisIntegrity,
  createThesisIntegrityEngine,
  parseTradeReviewText,
};
