export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Message { role: "assistant" | "user"; content: string }
export interface Column { key: string; label: string; required?: boolean }
/** The open question and how to draw it (built by rules.current_view on the backend). */
export interface Current {
  id: string; label: string; section: string; question: string; placeholder: string;
  kind: "text" | "longtext" | "choice" | "rows" | "checklist"; tier: "required" | "conditional" | "once";
  options: string[]; detail_if: string[]; detail_label: string;
  columns: Column[]; items: string[];
  suggestion: string; pick: string[]; can_leave_for_attorney: boolean;
}
export interface Session {
  id: string; done: boolean; messages: Message[]; warnings: string[];
  current: Current | null; progress: { total: number; done: number; attorney: number };
}
/** One of the firm's templates and how many of its blanks the answers so far can fill. */
export interface DraftDoc { id: string; title: string; filled: number; total: number; template_found: boolean }
/** An answer given with the on-screen controls; typed replies are sent as text instead. */
export type Answer =
  | { undecided: true } | { attorney: true }
  | { option: string; detail?: string; note?: string }
  | { rows: Record<string, string>[]; note?: string }
  | { checked: { item: string; note?: string }[]; note?: string };

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail ?? msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}
const post = (url: string, body: unknown) =>
  fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => fetch(`${API}/api/health`).then(j<{ ok: boolean }>),
  create: () => post(`${API}/api/sessions`, {}).then(j<Session>),
  get: (id: string) => fetch(`${API}/api/sessions/${id}`).then(j<Session>),
  say: (id: string, text: string) => post(`${API}/api/sessions/${id}/reply`, { text, use_llm: true }).then(j<Session>),
  answer: (id: string, answer: Answer) => post(`${API}/api/sessions/${id}/reply`, { answer }).then(j<Session>),
  reportUrl: (id: string, fmt: "md" | "docx") => `${API}/api/sessions/${id}/report.${fmt}`,
  documents: (id: string) => fetch(`${API}/api/sessions/${id}/documents`).then(j<DraftDoc[]>),
  documentUrl: (id: string, form: string) => `${API}/api/sessions/${id}/documents/${form}.docx`,
  exportUrl: (id: string) => `${API}/api/sessions/${id}/export.json`,
};
