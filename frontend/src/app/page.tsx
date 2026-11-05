"use client";
import { useEffect, useRef, useState } from "react";
import { api, Session } from "@/lib/api";
import { Markdown } from "@/components/Markdown";

const pretty = (name: string) => name.replace(/^Intake_Exemplar_\d_/, "").replace(/\.docx$/, "").replace(/_/g, " ");

export default function Page() {
  const [samples, setSamples] = useState<string[]>([]);
  const [s, setS] = useState<Session | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.samples().then((x) => setSamples(x.map((y) => y.name)))
      .catch(() => setError("Backend not running on port 8000."));
    const id = new URLSearchParams(window.location.search).get("s");
    if (id) api.get(id).then(setS).catch(() => {});
  }, []);
  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [s?.messages.length]);

  async function start(run: () => Promise<Session>) {
    setBusy(true); setError(null);
    try {
      const next = await run();
      setS(next);
      window.history.replaceState(null, "", `?s=${next.id}`);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); if (fileRef.current) fileRef.current.value = ""; }
  }

  async function send() {
    const t = text.trim();
    if (!t || !s || busy) return;
    setBusy(true); setError(null);
    setS({ ...s, messages: [...s.messages, { role: "user", content: t }] });
    setText("");
    try { setS(await api.reply(s.id, t)); }
    catch (e) { setError((e as Error).message); setS(s); setText(t); }
    finally { setBusy(false); }
  }

  const btn = "w-full rounded border border-rule bg-sheet px-3 py-1.5 text-left text-[14px] hover:bg-paper disabled:opacity-40";

  return (
    <div className="flex h-screen flex-col">
      <header className="border-b border-rule bg-sheet px-5 py-3 font-serif text-[17px]">LLC intake follow-up</header>
      <div className="flex min-h-0 flex-1">
        <aside className="w-64 shrink-0 space-y-6 overflow-y-auto border-r border-rule bg-sheet p-4 text-[14px]">
          <section>
            <h2 className="mb-2 font-sans text-[13px] font-medium text-ink-2">Import</h2>
            <button type="button" className={btn} disabled={busy} onClick={() => fileRef.current?.click()}>Upload .docx</button>
            <input ref={fileRef} type="file" accept=".docx" className="hidden"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) start(() => api.createFromUpload(f)); }} />
          </section>
          <section>
            <h2 className="mb-2 font-sans text-[13px] font-medium text-ink-2">Samples</h2>
            <div className="space-y-1.5">
              {samples.map((n) => (
                <button key={n} type="button" className={btn} disabled={busy} onClick={() => start(() => api.createFromSample(n))}>
                  {pretty(n)}
                </button>
              ))}
            </div>
          </section>
          <section>
            <h2 className="mb-2 font-sans text-[13px] font-medium text-ink-2">Export</h2>
            <div className="space-y-1.5">
              {s ? (
                <>
                  <a className={btn + " block"} href={api.reportUrl(s.id, "docx")}>Report (Word)</a>
                  <a className={btn + " block"} href={api.reportUrl(s.id, "md")}>Report (Markdown)</a>
                  <a className={btn + " block"} href={api.exportUrl(s.id)}>Data (JSON)</a>
                </>
              ) : (
                ["Report (Word)", "Report (Markdown)", "Data (JSON)"].map((l) => <button key={l} type="button" className={btn} disabled>{l}</button>)
              )}
            </div>
          </section>
        </aside>

        <main className="flex min-w-0 flex-1 flex-col">
          <div className="flex-1 overflow-y-auto px-6 py-5">
            <div className="mx-auto max-w-3xl space-y-4">
              {s?.messages.map((m, i) => (
                <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div className={`max-w-[85%] rounded-lg px-4 py-2.5 text-[15px] ${m.role === "user" ? "bg-seal text-white" : "border border-rule bg-sheet"}`}>
                    {m.role === "user" ? <p className="whitespace-pre-wrap">{m.content}</p> : <Markdown text={m.content} />}
                  </div>
                </div>
              ))}
              {busy && <p className="text-[13px] text-ink-3">…</p>}
              {s?.warnings.map((w, i) => <p key={i} className="text-[13px] text-amber">{w}</p>)}
              {error && <p className="text-[13px] text-oxblood">{error}</p>}
              <div ref={bottom} />
            </div>
          </div>
          <form onSubmit={(e) => { e.preventDefault(); send(); }} className="border-t border-rule bg-sheet px-6 py-3">
            <div className="mx-auto flex max-w-3xl items-end gap-2">
              <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} disabled={!s}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
                placeholder={!s ? "Upload a form or pick a sample" : s.done ? "Intake complete — type \"go back\" to change the last answer" : "Type your answer…"}
                className="flex-1 resize-none rounded border border-rule bg-paper px-3 py-2 text-[15px] outline-none focus:border-seal disabled:opacity-50" />
              <button type="submit" disabled={busy || !s || !text.trim()}
                className="rounded bg-ink px-4 py-2 text-[14px] font-medium text-white disabled:opacity-40">Send</button>
            </div>
          </form>
        </main>
      </div>
    </div>
  );
}
