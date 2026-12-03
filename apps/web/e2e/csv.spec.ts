import { expect, test } from "@playwright/test";

import { toCsv } from "../src/lib/csv";

// ARCH-170: no text cell may be read as a formula, whichever separator the spreadsheet uses. No browser needed.
test("CSV export makes every text cell safe and keeps numbers as numbers", () => {
  for (const bad of ["=1+1", " =1+1", "+1", "-1", "@x", "＝1+1", "＋1", "－1", "＠x"]) expect(toCsv([[bad]])).toBe(`"'${bad}"`);
  for (const split of ["a;=1+1", "a\t=1+1", "a\r=1+1", "a\n=1+1", 'a";=1+1'])
    for (const cell of toCsv([[split]]).split(/[;\t\r\n]/)) expect(cell).not.toMatch(/^["'\s]*[=+\-@]/);
  expect(toCsv([["a;=1+1"]])).not.toContain(";");
  expect(toCsv([['say "hi"', -5, 12.5]])).toBe('"say ""hi""","-5","12.5"');
});
