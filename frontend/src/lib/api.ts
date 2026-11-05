export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Message { role: "assistant" | "user"; content: string }
export interface Session { id: string; form_name: string; done: boolean; messages: Message[]; warnings: string[] }

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail ?? msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}

export const api = {
  samples: () => fetch(`${API}/api/samples`).then(j<{ name: string }[]>),
  createFromSample: (sample: string) =>
    fetch(`${API}/api/sessions`, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ sample, use_llm: true }) }).then(j<Session>),
  createFromUpload: (file: File) => {
    const fd = new FormData(); fd.append("file", file);
    return fetch(`${API}/api/sessions/upload?use_llm=true`, { method: "POST", body: fd }).then(j<Session>);
  },
  get: (id: string) => fetch(`${API}/api/sessions/${id}`).then(j<Session>),
  reply: (id: string, text: string) =>
    fetch(`${API}/api/sessions/${id}/reply`, { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ text, use_llm: true }) }).then(j<Session>),
  reportUrl: (id: string, fmt: "md" | "docx") => `${API}/api/sessions/${id}/report.${fmt}`,
  exportUrl: (id: string) => `${API}/api/sessions/${id}/export.json`,
};
