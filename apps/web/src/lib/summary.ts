// Style for a check summary (ARCH-193). The API decides the tone; green exists only for a verified
// rule pack, so a provisional result can never render as an approval.
export type SummaryTone = "verified" | "neutral" | "fail";

export const SUMMARY_STYLE: Record<SummaryTone, string> = {
  verified: "text-green-700",
  neutral: "text-stone-700",
  fail: "text-red-700",
};
