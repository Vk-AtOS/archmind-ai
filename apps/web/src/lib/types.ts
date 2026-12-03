// Mirrors the API's Pydantic models (apps/api/archmind). ponytail: hand-written; switch to an
// OpenAPI-generated client once the API surface stops changing every week.

export type Me = { id: string; email: string; name: string; org_id: string; role: string };
export type Project = { id: string; name: string; location: string; rule_pack: string; rule_note: string; rule_pack_status: "provisional" | "verified"; rate_table: string; created_at: string };
export type RateTable = { id: string; label: string; status: string; source: string; currency: string };
export type RulePack = { id: string; jurisdiction: string; status_note: string };

export type OptionSummary = {
  id: string;
  label: string;
  score: number;
  failed_checks: number;
  unknown_checks: number;
  rule_pack_status: "provisional" | "verified";
  summary_tone: "verified" | "neutral" | "fail";
  summary_text: string;
  built_up_m2: number;
  estimate_total: number;
  currency: string;
};
export type BriefOut = { id: string; created_at: string; data: Record<string, unknown>; options: OptionSummary[] };

export type Rect = { x: number; y: number; w: number; d: number };
export type Room = { id: string; type: string; name: string; floor: number; rect: Rect; target_area_m2: number };
export type Floor = { level: number; footprint: Rect; corridor: Rect | null; stair: Rect | null; terrace: Rect | null; rooms: Room[] };
export type Layout = { id: string; plot: Rect; floors: Floor[]; rule_pack: string; generator_version: string };

/** The same walls and openings as the plan and the IFC model (walls.py). */
export type Wall = { floor: number; x1: number; y1: number; x2: number; y2: number; thickness: number };
export type Opening = { floor: number; kind: "door" | "window"; x: number; y: number; width: number; horizontal: boolean };

export type Check = {
  rule_id: string;
  subject: string;
  result: "pass" | "fail" | "unknown";
  measured: number | null;
  limit: number | null;
  unit: string;
  rule_status: string;
};
export type QuantityLine = { item_id: string; description: string; qty: number; unit: string; method: string };
export type EstimateLine = { item_id: string; description: string; qty: number; unit: string; rate: number; amount: number };
export type OptionDetail = {
  id: string;
  project_id: string;
  label: string;
  layout: Layout;
  walls: Wall[];
  openings: Opening[];
  rule_note: string;
  rule_pack_status: "provisional" | "verified";
  summary_tone: "verified" | "neutral" | "fail";
  summary_text: string;
  checks: Check[];
  quantities: { lines: QuantityLine[]; version: string };
  estimate: {
    lines: EstimateLine[];
    total: number;
    currency: string;
    warnings: string[];
    label: string;
    exclusions: string[];
    rate_table: string;
    rate_label: string;
  };
  schedule: { floor: number; name: string; width_m: number; depth_m: number; area_m2: number }[];
};

export const money = (v: number, currency: string) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency, maximumFractionDigits: 0 }).format(v);

// Knowledge library (ARCH-197). Every passage is shown with its source; status is always "summary-unverified".
export type KnowledgeSource = {
  id: string;
  title: string;
  jurisdiction: string;
  kind: string;
  publisher: string;
  source_title: string;
  source_url: string;
  source_date: string;
  retrieved: string;
  licence: string;
  status: string;
  source_opened: boolean;
  topics: string[];
};
export type KnowledgeResult = { passage_id: string; heading: string; snippet: string; body: string; rank: number; source: KnowledgeSource };
export type KnowledgeSearch = { query: string; count: number; results: KnowledgeResult[] };
export type KnowledgeList = {
  total: number;
  by_jurisdiction: Record<string, number>;
  by_kind: Record<string, number>;
  items: (KnowledgeSource & { passage_count: number })[];
};
export type KnowledgeCard = KnowledgeSource & { passages: { id: string; heading: string; body: string }[] };

/** What the project's rule pack asks for on a plot, in metres (GET /projects/{id}/default-setbacks). */
export type DefaultSetbacks = { front: number; rear: number; left: number; right: number; source: string };
