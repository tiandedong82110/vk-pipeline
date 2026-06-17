// json-fix - Safe LLM output JSON parser
// Rules:
//   1. Strip whitespace and optional code-block wrapper
//   2. On JSON.parse failure, try regex to fix unquoted keys
//   3. Re-parse; if still failing, throw error

export class JSONParseError extends Error {
  constructor(message: string, public readonly raw: string) {
    super(message);
    this.name = "JSONParseError";
  }
}

function extractOuterJSON(s: string): string | null {
  for (const pattern of [
    /(\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})/,
    /(\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\])/,
  ]) {
    const m = s.match(pattern);
    if (m) return m[1];
  }
  return null;
}

function repairJSON(s: string): string {
  // 1. Unquoted keys: {key: -> {"key":
  s = s.replace(/(?<=[{,])\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*:/g, '`$1`":');
  // 2. Single-quote keys
  s = s.replace(/(?<={|,)\s*'([^']*)'\s*:/g, '`$1`":');
  // 3. Single-quote values
  s = s.replace(/(?<=:)\s*'([^'"]*(?:\.[^'"]*)*)'\s*(?=[,\]\}\n\r])/g, '`$1`");
  // 4. Trailing commas
  s = s.replace(/,\s*([\]\}])/g, "$1");
  return s;
}

export function safeJsonParse(text: string, label = "LLM output"): unknown {
  let s = text.trim();
  // Strip code block wrappers
  s = s.replace(/^\`\`\`(?:json)?\s*/gi, "").trim();
  s = s.replace(/\s*\`\`\`$/gi, "").trim();

  const payload = extractOuterJSON(s) ?? s;

  try {
    return JSON.parse(payload);
  } catch {
    const repaired = repairJSON(payload);
    try {
      return JSON.parse(repaired);
    } catch (e: unknown) {
      const rawDisplay = payload.length > 500 ? payload.slice(0, 500) + "..." : payload;
      throw new JSONParseError(
        `${label} JSON parse failed: ${e}` +
        `\nOriginal: ${rawDisplay}` +
        `\nRepaired: ${repaired}`,
        payload,
      );
    }
  }
}