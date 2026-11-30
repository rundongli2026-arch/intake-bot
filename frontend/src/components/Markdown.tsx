/** Renders the tiny Markdown subset assistant messages use: **bold**, numbered and bulleted lists, paragraphs. */
function inline(text: string): React.ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((p, i) =>
    p.startsWith("**") && p.endsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : <span key={i}>{p}</span>
  );
}

export function Markdown({ text }: { text: string }) {
  const blocks = text.split(/\n\s*\n/);
  return (
    <div className="bubble">
      {blocks.map((b, i) => {
        const lines = b.split("\n").filter(Boolean);
        if (lines.length && lines.every((l) => /^\d+\.\s/.test(l))) {
          return <ol key={i}>{lines.map((l, k) => <li key={k}>{inline(l.replace(/^\d+\.\s/, ""))}</li>)}</ol>;
        }
        const head = lines.filter((l) => !/^-\s/.test(l)), items = lines.filter((l) => /^-\s/.test(l));
        if (items.length) {
          return (
            <div key={i}>
              {head.length > 0 && <p>{inline(head.join(" "))}</p>}
              <ul className="list-disc pl-5">{items.map((l, k) => <li key={k}>{inline(l.replace(/^-\s/, ""))}</li>)}</ul>
            </div>
          );
        }
        return <p key={i}>{inline(lines.join(" "))}</p>;
      })}
    </div>
  );
}
