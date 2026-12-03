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

// Chat assistant (ARCH-201): mirrors archmind/assistant/schemas.py and routers/assistant.py.
export type EditOp = Record<string, unknown> & { op: "move_wall" | "resize_room" | "change_brief" };
export type TemperatureDifference = {
  annual_mean_k: number;
  display: string;
  direction: "warmer" | "cooler" | "no change";
  hottest_month_k: number;
  heat_loss_w_k: number;
  before_c: number;
  after_c: number;
  orientation_assumed: boolean;
  orientation_note: string;
  caveat: string;
  unverified_figures: number;
};
export type ChatCheckLine = { rule_id: string; subject: string; measured_after: number | null; limit: number | null; unit: string; provisional: boolean };
export type ChatChecks = {
  newly_failing: ChatCheckLine[];
  newly_resolved: ChatCheckLine[];
  unchanged_count: number;
  summary_before: string;
  summary_after: string;
};
export type ChatCost = { currency: string; total_before: number; total_after: number; delta: number; label: string };
export type ChatRoomChange = { room_id: string; name: string; floor: number; status: string; before: string; after: string };
export type ChatAlternative = { label: string; rooms: number; floors: number; checks: ChatChecks; cost: ChatCost; temperature: TemperatureDifference | null };
export type ChatProposal = {
  ok: boolean;
  refused: { code: string; message: string } | null;
  op: EditOp | null;
  kind: "revision" | "regeneration" | null;
  summary: string;
  notes: string[];
  rooms: ChatRoomChange[];
  checks: ChatChecks | null;
  cost: ChatCost | null;
  temperature: TemperatureDifference | null;
  alternatives: ChatAlternative[];
};
export type ChatCitation = {
  passage_id: string;
  heading: string;
  text: string;
  source_id: string;
  title: string;
  publisher: string;
  source_url: string;
  source_date: string;
  licence: string;
  jurisdiction: string;
  kind: string;
  status: string;
  source_opened: boolean;
  marker: string;
};
export type ChatMessage = {
  id: string;
  option_id: string;
  role: "user" | "assistant";
  text: string;
  proposal: ChatProposal | null;
  citations: ChatCitation[];
  provider: string;
  created_at: string;
};
export type ChatState = {
  provider: { name: string; label: string; unavailable: string | null };
  can_edit: boolean;
  messages: ChatMessage[];
  examples: string[];
  max_chars: number;
};
