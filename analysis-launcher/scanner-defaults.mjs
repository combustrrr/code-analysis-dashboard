export const OPT_IN_SCANNERS = new Set([
  'coderabbit-ai-advisory',
  'ext-governed-ai-reviewer',
  'github-secret-protection-posture',
]);

export function isDefaultScanner(channel) {
  return !OPT_IN_SCANNERS.has(channel);
}
