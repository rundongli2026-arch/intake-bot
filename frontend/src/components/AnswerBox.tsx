"use client";
import { useState } from "react";
import { Answer, Current } from "@/lib/api";

const input = "w-full rounded border border-rule bg-paper px-3 py-2 text-[15px] outline-none focus:border-seal";
const primary = "rounded bg-ink px-4 py-2 text-[14px] font-medium text-white disabled:opacity-40";
const quiet = "rounded border border-rule bg-sheet px-3 py-1.5 text-[13px] text-ink-2 hover:bg-paper disabled:opacity-40";

/** The answer controls for the open question: buttons, rows, a checklist or a text box, chosen by the question's kind. */
export function AnswerBox({ q, busy, onSay, onAnswer }: {
  q: Current; busy: boolean; onSay: (text: string) => void; onAnswer: (a: Answer) => void;
}) {
  const [text, setText] = useState("");
  const [option, setOption] = useState<string | null>(null);
  const [detail, setDetail] = useState("");
  const [note, setNote] = useState("");
  const [rows, setRows] = useState<Record<string, string>[]>([{}]);
  const [checked, setChecked] = useState<Record<string, string | undefined>>({});

  const withNote = <T extends object>(a: T) => (note.trim() ? { ...a, note: note.trim() } : a);
  const needsDetail = option !== null && q.detail_if.includes(option);
  const label = "block text-[12px] font-medium text-ink-2";
  const head = (
    <p className="text-[14px] font-medium">
      <span className="mr-2 text-[12px] font-normal text-ink-3">{q.section}</span>{q.question}
    </p>
  );
  const noteBox = (
    <label className={label}>Note (optional)
      <input className={input + " mt-1 font-normal"} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Anything you want to add, or a question for the attorney" />
    </label>
  );
  const escape = (
    <div className="flex flex-wrap gap-2">
      <button type="button" className={quiet} disabled={busy} onClick={() => onAnswer({ undecided: true })}>Not sure yet</button>
      {q.can_leave_for_attorney && (
        <button type="button" className={quiet} disabled={busy} onClick={() => onAnswer({ attorney: true })}>Leave it for the attorney</button>
      )}
    </div>
  );

  if (q.kind === "choice") {
    return (
      <div className="space-y-2">
        {head}
        <div className="flex flex-wrap gap-2">
          {q.options.map((o) => (
            <button key={o} type="button" disabled={busy} onClick={() => setOption(o)}
              className={`rounded border px-3 py-2 text-[14px] ${option === o ? "border-seal bg-seal text-white" : "border-rule bg-sheet hover:bg-paper"}`}>
              {o}
            </button>
          ))}
        </div>
        {needsDetail && (
          <label className={label}>{q.detail_label}
            <textarea className={input + " mt-1 font-normal"} rows={2} value={detail} onChange={(e) => setDetail(e.target.value)} />
          </label>
        )}
        {noteBox}
        <div className="flex items-center justify-between gap-2">
          {escape}
          <button type="button" className={primary} disabled={busy || option === null}
            onClick={() => option && onAnswer(withNote({ option, ...(needsDetail ? { detail: detail.trim() } : {}) }))}>Send</button>
        </div>
      </div>
    );
  }

  if (q.kind === "rows") {
    const set = (i: number, key: string, v: string) => setRows(rows.map((r, n) => (n === i ? { ...r, [key]: v } : r)));
    const grid = { gridTemplateColumns: `repeat(${q.columns.length}, minmax(0, 1fr)) 2.25rem` };
    return (
      <div className="space-y-2">
        {head}
        <div className="grid gap-2" style={grid}>
          {q.columns.map((c) => <span key={c.key} className={label}>{c.label}{c.required ? " *" : ""}</span>)}
          <span />
        </div>
        {rows.map((r, i) => (
          <div key={i} className="grid gap-2" style={grid}>
            {q.columns.map((c) => (
              <input key={c.key} className={input} value={r[c.key] ?? ""} onChange={(e) => set(i, c.key, e.target.value)}
                aria-label={`${c.label}, row ${i + 1}`} />
            ))}
            <button type="button" className={quiet} disabled={rows.length === 1} aria-label={`Remove row ${i + 1}`}
              onClick={() => setRows(rows.filter((_, n) => n !== i))}>×</button>
          </div>
        ))}
        <button type="button" className={quiet} onClick={() => setRows([...rows, {}])}>+ Add a row</button>
        {noteBox}
        <div className="flex items-center justify-between gap-2">
          {escape}
          <button type="button" className={primary} disabled={busy} onClick={() => onAnswer(withNote({ rows }))}>
            {rows.some((r) => Object.values(r).some((v) => v?.trim())) ? "Send" : "None"}
          </button>
        </div>
      </div>
    );
  }

  if (q.kind === "checklist") {
    return (
      <div className="space-y-2">
        {head}
        {q.items.map((item) => (
          <div key={item} className="space-y-1">
            <label className="flex items-start gap-2 text-[14px]">
              <input type="checkbox" className="mt-1" checked={item in checked}
                onChange={(e) => { const next = { ...checked }; if (e.target.checked) next[item] = ""; else delete next[item]; setChecked(next); }} />
              <span>{item}</span>
            </label>
            {item in checked && (
              <input className={input} value={checked[item] ?? ""} placeholder="Note about this document (optional)"
                onChange={(e) => setChecked({ ...checked, [item]: e.target.value })} />
            )}
          </div>
        ))}
        {noteBox}
        <div className="flex items-center justify-between gap-2">
          {escape}
          <button type="button" className={primary} disabled={busy}
            onClick={() => onAnswer(withNote({ checked: Object.entries(checked).map(([item, n]) => ({ item, note: n?.trim() || undefined })) }))}>
            {Object.keys(checked).length ? "Send" : "None of these"}
          </button>
        </div>
      </div>
    );
  }

  // text and longtext: typed, with "same as above" and name buttons where the question offers them
  const send = () => { const t = text.trim(); if (t && !busy) onSay(t); };
  return (
    <form onSubmit={(e) => { e.preventDefault(); send(); }} className="space-y-2">
      {head}
      {(q.suggestion || q.pick.length > 0) && (
        <div className="flex flex-wrap gap-2">
          {q.suggestion && <button type="button" className={quiet} onClick={() => setText(q.suggestion)}>Same as above</button>}
          {q.pick.map((name) => <button key={name} type="button" className={quiet} onClick={() => setText(name)}>{name}</button>)}
        </div>
      )}
      <textarea className={input + " resize-none"} rows={q.kind === "longtext" ? 4 : 2} value={text} autoFocus
        onChange={(e) => setText(e.target.value)} placeholder={q.placeholder || "Type your answer…"}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && q.kind === "text") { e.preventDefault(); send(); } }} />
      <div className="flex items-center justify-between gap-2">
        {escape}
        <button type="submit" className={primary} disabled={busy || !text.trim()}>Send</button>
      </div>
    </form>
  );
}
