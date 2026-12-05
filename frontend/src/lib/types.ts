export interface Bundle {
  bundle_id: string
  anchor: string
  label: string | null
  members: string[]
  decision: 'accept' | 'split' | 'reject' | 'needs_discussion' | null
  sim_score: number
  struct: number
  semantic: number
  ai_review_json: Record<string, unknown> | null
  weak_pairs: [string, string][]
  // Set when the bundle came from the AI Suggestions button, so it stays labeled as AI output.
  ai_suggested?: boolean
  // Set once the user merges, splits or renames the bundle, so AI Suggestions won't replace it.
  user_edited?: boolean
  // Model, question and threshold the AI scored this bundle with; exported in the provenance file.
  ai_run?: Record<string, unknown> | null
}

export interface EdgeRow {
  from_term: string
  to_term: string
  weight: number
  // 1 supportive | -1 detracting | 0 unclassified (no polarity label — not counted as support)
  effect: 1 | -1 | 0
  composite_id: string
  // false = undirected pair, stored in a fixed sorted order so groups line up.
  // Absent on edges from older sessions, which are left exactly as they were.
  directed?: boolean
}

export interface TermRow {
  term: string
  frequency: number
}

export interface ParsedUpload {
  terms: TermRow[]
  edges: EdgeRow[]
  n_terms: number
  n_edges: number
  n_positive: number
  n_negative: number
  n_unclassified?: number
  directed?: boolean
}

export interface Contributor {
  id: string        // "C01", "C02", ...
  label: string
  data: ParsedUpload | null
}

export interface ModelConfig {
  endpoint: string
  model: string
  apiKey: string
}

export interface AppState {
  project: { name: string; defining_term: string }
  contributors: Contributor[]
  bundles: Bundle[]
  semThresh: number
  structThresh: number
  modelConfig: ModelConfig | null
  ownerToken: string | null
  stage: 'gather' | 'consolidate' | 'export'
  canonicalTerms: TermRow[]
  recodedEdges: EdgeRow[]
}
