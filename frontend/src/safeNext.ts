/** Where to go after signing in: only a path on this site, never another origin. */
export function safeNext(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//")) return "/";
  if (value.includes("\\") || /^\/*[a-z][a-z0-9+.-]*:/i.test(value)) return "/";
  return value;
}
