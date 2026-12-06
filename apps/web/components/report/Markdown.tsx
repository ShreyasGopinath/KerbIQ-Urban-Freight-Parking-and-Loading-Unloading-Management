/**
 * Minimal, safe markdown for project docs (ASSUMPTIONS.md, VALIDATION.md):
 * headings, paragraphs, ordered/unordered lists, **bold**, `code`, links.
 * Renders React elements only (never raw HTML). Tables and math are shown
 * as plain text.
 */
import type { ReactNode } from "react";

function inline(text: string, key: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[\^\d+\]|\[[^\]]+\]\([^)]+\))/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("**")) out.push(<strong key={`${key}-${i++}`}>{t.slice(2, -2)}</strong>);
    else if (t.startsWith("`")) out.push(<code key={`${key}-${i++}`} className="num">{t.slice(1, -1)}</code>);
    else if (t.startsWith("[^")) out.push(<sup key={`${key}-${i++}`} className="num text-[0.7em] text-flow">[{t.slice(2, -1)}]</sup>);
    else {
      const [, label, href] = /\[([^\]]+)\]\(([^)]+)\)/.exec(t)!;
      out.push(/^https?:\/\//.test(href) ? <a key={`${key}-${i++}`} href={href} className="underline">{label}</a> : label);
    }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function Markdown({ source, skipTitle = true }: { source: string; skipTitle?: boolean }) {
  const blocks: ReactNode[] = [];
  const lines = source.split("\n");
  let list: { ordered: boolean; items: string[] } | null = null;
  let para: string[] = [];
  const flush = (k: number) => {
    if (para.length) blocks.push(<p key={`p${k}`}>{inline(para.join(" "), `p${k}`)}</p>);
    para = [];
    if (list) {
      const items = list.items.map((it, j) => <li key={j}>{inline(it, `l${k}-${j}`)}</li>);
      blocks.push(list.ordered ? <ol key={`o${k}`} className="list-decimal pl-5">{items}</ol> : <ul key={`u${k}`} className="list-disc pl-5">{items}</ul>);
    }
    list = null;
  };
  lines.forEach((raw, k) => {
    const line = raw.trimEnd();
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    const ol = /^\s*\d+\.\s+(.*)$/.exec(line);
    const ul = /^\s*[-*]\s+(.*)$/.exec(line);
    if (h) {
      flush(k);
      if (skipTitle && h[1].length === 1) return;
      const L = h[1].length;
      blocks.push(L <= 2 ? <h3 key={k} className="mt-4 font-semibold">{inline(h[2], `h${k}`)}</h3> : <h4 key={k} className="mt-3 font-medium">{inline(h[2], `h${k}`)}</h4>);
    } else if (ol || ul) {
      if (para.length) flush(k);
      const ordered = !!ol;
      if (!list || list.ordered !== ordered) {
        flush(k);
        list = { ordered, items: [] };
      }
      list.items.push((ol ?? ul)![1]);
    } else if (!line.trim() || /^---+$/.test(line) || line.startsWith("|")) {
      flush(k);
    } else if (line.startsWith(">")) {
      flush(k);
      blocks.push(<blockquote key={k} className="border-l-2 border-line-strong pl-3">{inline(line.replace(/^>\s?/, ""), `q${k}`)}</blockquote>);
    } else {
      para.push(line.trim());
    }
  });
  flush(lines.length);
  return <div className="space-y-2">{blocks}</div>;
}

/** The section of a markdown document under a heading that starts with `title`. */
export function section(md: string, title: string): string {
  const lines = md.split("\n");
  const start = lines.findIndex((l) => /^#{1,3}\s/.test(l) && l.replace(/^#+\s*/, "").replace(/^\d+\.\s*/, "").startsWith(title));
  if (start < 0) return "";
  const level = lines[start].match(/^#+/)![0].length;
  const end = lines.findIndex((l, i) => i > start && /^#{1,3}\s/.test(l) && l.match(/^#+/)![0].length <= level);
  return lines.slice(start + 1, end < 0 ? undefined : end).join("\n");
}
