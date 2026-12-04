export function acceptStatus(response: string, nonce: string, attempt: string, now: number): boolean {
  if (!response.endsWith("\n")) return false;
  const fields = response.slice(0, -1).split(" ");
  if (fields.length !== 7 || fields[0] !== "ready" || fields[1] !== nonce || fields[2] !== attempt
    || !fields.slice(3).every((field) => /^[0-9]{13}$/.test(field))) return false;
  const [started, received, preLink, launchBy] = fields.slice(3).map(Number);
  return received >= started && preLink >= received
    && launchBy === started + 250 && now >= preLink && now <= launchBy;
}
