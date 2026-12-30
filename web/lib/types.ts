import type { Final, Stage } from "./outcome";
export type { Source, Stage } from "./outcome";

export interface Turn {
  id: string;
  query: string;
  answer: Final | null;
  stage: Stage | null;
  streaming: boolean;
  error?: string;
}
