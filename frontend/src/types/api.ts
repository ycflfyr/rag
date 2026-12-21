export interface Evidence {
  source: string
  path?: string
  chunk_uid?: string
  citation_id?: string
  excerpt: string
  score?: number
  rank?: number
  accepted?: boolean
  metadata?: { page_start?: number | null; page_end?: number | null; chunk_index?: number }
}

export interface Answer {
  answer: string
  sources: Evidence[]
  citations: Evidence[]
  generation_mode: 'llm' | 'fallback' | 'refusal' | 'extractive'
  answer_status?: string
  model_error?: string
}

export interface DocumentVersion { version: number; content_hash: string; updated_at: string; current: boolean }
export interface LibraryDocument {
  id: string; name: string; path: string; size: number; type: string;
  parse_status: 'parsed' | 'failed'; parse_error: string | null;
  index_status: 'indexed' | 'unindexed' | 'updating'; chunk_count: number;
  version: number; content_hash: string; updated_at: string
}
export interface DocumentDetail extends LibraryDocument { content: string; chunks: { chunk_uid: string; text: string; metadata: { page_start?: number | null; chunk_index?: number } }[] }
export interface IndexSummary { documents: number; chunks: number }
export interface ModelCall { at: string; elapsed_ms: number | null; error_type?: string; usage?: { total_tokens?: number } }
export interface Health {
  status: string
  knowledge_base: IndexSummary
  provider?: { state: string; model?: string; last_call?: ModelCall; last_error?: ModelCall }
}
export interface AuthUser { username: string; role: 'viewer' | 'editor' | 'admin'; auth_enabled: boolean }
export interface RetrievalResult { sources: Evidence[]; strategy: string; min_score: number; elapsed_ms: number }
