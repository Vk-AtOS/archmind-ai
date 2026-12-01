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
