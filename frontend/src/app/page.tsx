"use client";
import { useEffect, useRef, useState } from "react";
import { Answer, api, DraftDoc, Session } from "@/lib/api";
import { AnswerBox } from "@/components/AnswerBox";
import { Markdown } from "@/components/Markdown";

export default function Page() {
  const [s, setS] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [back, setBack] = useState("");
  const [docs, setDocs] = useState<DraftDoc[]>([]);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.health().catch(() => setError("Backend not running on port 8000."));
    const id = new URLSearchParams(window.location.search).get("s");
    if (id) api.get(id).then(setS).catch(() => {});
  }, []);
  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [s?.messages.length, s?.current?.id]);
  useEffect(() => { if (s) api.documents(s.id).then(setDocs).catch(() => setDocs([])); }, [s?.id, s?.messages.length]);

  async function run(call: () => Promise<Session>) {
    if (busy) return;
    setBusy(true); setError(null);
    try {
      const next = await call();
      setS(next);
      window.history.replaceState(null, "", `?s=${next.id}`);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  const say = (text: string) => s && run(() => api.say(s.id, text));
  const answer = (a: Answer) => s && run(() => api.answer(s.id, a));

  const btn = "w-full rounded border border-rule bg-sheet px-3 py-1.5 text-left text-[14px] hover:bg-paper disabled:opacity-40";
  const p = s?.progress;

  return (
    <div className="flex h-screen flex-col">
      <header className="border-b border-rule bg-sheet px-5 py-3 font-serif text-[17px]">LLC intake assistant</header>
      <div className="flex min-h-0 flex-1">
        <aside className="w-64 shrink-0 space-y-6 overflow-y-auto border-r border-rule bg-sheet p-4 text-[14px]">
          <section>
            <h2 className="mb-2 font-sans text-[13px] font-medium text-ink-2">Intake</h2>
            <button type="button" className={btn} disabled={busy} onClick={() => run(api.create)}>Start a new intake</button>
            {p && <p className="mt-2 text-[13px] text-ink-3">{p.done} of {p.total} questions done{p.attorney ? ` · ${p.attorney} for the attorney` : ""}</p>}
          </section>
          {s && docs.length > 0 && (
            <section>
              <h2 className="mb-2 font-sans text-[13px] font-medium text-ink-2">Draft documents</h2>
              <div className="space-y-1.5">
                {docs.map((d) => d.template_found ? (
                  <a key={d.id} className={btn + " block"} href={api.documentUrl(s.id, d.id)}>
                    {d.title}<span className="block text-[12px] text-ink-3">{d.filled} of {d.total} blanks filled</span>
                  </a>
                ) : (
                  <p key={d.id} className="text-[12px] text-ink-3">{d.title}: template file not in templates/</p>
                ))}
              </div>
            </section>
          )}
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
              {!s && <p className="text-[15px] text-ink-3">Choose “Start a new intake” to begin.</p>}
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
          {s && (
            <div className="max-h-[60vh] overflow-y-auto border-t border-rule bg-sheet px-6 py-3">
              <div className="mx-auto max-w-3xl">
                {s.current ? (
                  <AnswerBox key={`${s.current.id}:${s.messages.length}`} q={s.current} busy={busy} onSay={say} onAnswer={answer} />
                ) : (
                  <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (back.trim()) { say(back.trim()); setBack(""); } }}>
                    <input value={back} onChange={(e) => setBack(e.target.value)} placeholder={'Intake complete — type "go back" to change the last answer'}
                      className="flex-1 rounded border border-rule bg-paper px-3 py-2 text-[15px] outline-none focus:border-seal" />
                    <button type="submit" disabled={busy || !back.trim()} className="rounded bg-ink px-4 py-2 text-[14px] font-medium text-white disabled:opacity-40">Send</button>
                  </form>
                )}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
