export type Stage = "searching" | "ranking" | "generating";

export interface Source {
  file_name: string;
  page_number: string | number;
  chunk_id: string;
  section_id: string;
  score: number;
  text_preview: string;
}

export type Grounding = "grounded" | "none";

export interface Answer {
  text: string;
  refused: boolean;
  confidence: number;
  sources: Source[];
}

export interface Turn {
  id: string;
  query: string;
  answer: Answer;
  /** Live stage while streaming; null once complete. */
  stage: Stage | null;
  streaming: boolean;
  error?: string;
}
