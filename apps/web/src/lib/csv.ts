/**
 * Rows to CSV that is safe to open in a spreadsheet (ARCH-170). Text can come from users, and quoting
 * alone does not stop a cell from running as a formula. Some regions also split columns on ";" or tab,
 * so those and line breaks become spaces, and text that starts like a formula gets a leading
 * apostrophe. Numbers stay as they are.
 */
export function toCsv(rows: (string | number)[][]): string {
  const cell = (v: string | number) => {
    if (typeof v === "number") return `"${v}"`;
    const text = v.replace(/[;\p{Cc}\u2028\u2029]/gu, " ");
    return `"${(/^[\s"']*[=+\-@＝＋－＠]/u.test(text) ? `'${text}` : text).replaceAll('"', '""')}"`;
  };
  return rows.map((r) => r.map(cell).join(",")).join("\n");
}

/** SHA-256 of what the browser produced, hex. Sent to the audit trail instead of the content. */
export async function sha256Hex(text: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(d), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Records that this browser exported a file (ARCH-90). Failure to record is shown, not hidden. */
export async function recordExport(api: <T>(path: string, init?: { method?: string; body?: unknown }) => Promise<T>, optionId: string, format: "csv" | "report", content: string) {
  await api(`/options/${optionId}/exports`, { method: "POST", body: { format, sha256: await sha256Hex(content) } });
}
