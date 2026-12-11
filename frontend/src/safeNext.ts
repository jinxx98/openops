const PROBE_ORIGIN = "http://openops.invalid";

/** Where to go after signing in: only a path on this site, never another origin.
 *  Browsers drop tabs and newlines while parsing URLs ("/\t/evil" becomes "//evil"),
 *  so control characters and whitespace are rejected before the origin check. */
export function safeNext(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return "/";
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001F\u007F\s\\]/.test(value)) return "/";
  if (/^\/*[a-z][a-z0-9+.-]*:/i.test(value)) return "/";
  try {
    if (new URL(value, PROBE_ORIGIN).origin !== PROBE_ORIGIN) return "/";
  } catch {
    return "/";
  }
  return value;
}
