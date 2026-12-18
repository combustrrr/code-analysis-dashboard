export function safeHttpsUrl(value: unknown): string | undefined {
  if (typeof value !== 'string' || !value.trim()) return undefined;
  const candidate=value.trim();
  const authority=candidate.slice('https://'.length).split(/[/?#]/,1)[0];
  if (!/^https:\/\/[^/]/i.test(candidate) || /[\\\u0000-\u0020\u007f]/.test(candidate) || authority.endsWith(':')) return undefined;
  try {
    const url = new URL(candidate);
    return url.protocol === 'https:' && Boolean(url.hostname) && !url.username && !url.password ? url.href : undefined;
  } catch {
    return undefined;
  }
}

export function safeGithubUrl(value: unknown): string | undefined {
  if (typeof value !== 'string' || !value.trim()) return undefined;
  try {
    const url = new URL(value);
    if (url.protocol !== 'https:' || !['github.com', 'www.github.com'].includes(url.hostname.toLowerCase()) || url.username || url.password || url.port) return undefined;
    return value;
  } catch {
    return undefined;
  }
}
