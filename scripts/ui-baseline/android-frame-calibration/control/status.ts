export function classifyStatus(response: string, nonce: string, attempt: string, now: number, firstFrameBudgetMs: number) {
  if (!response.endsWith("\n")) return "format";
  const fields = response.slice(0, -1).split(" ");
  if (fields.length !== 7 || fields[0] !== "ready"
    || !fields.slice(3).every((field) => /^[0-9]{13}$/.test(field))) return "format";
  if (fields[1] !== nonce || fields[2] !== attempt) return "identity";
  const [started, received, preLink, launchBy] = fields.slice(3).map(Number);
  if (received < started || preLink < received || launchBy !== started + firstFrameBudgetMs) return "clock-order";
  if (!(now >= preLink)) return "early";
  if (!(now <= launchBy)) return "late";
  return "ready";
}
