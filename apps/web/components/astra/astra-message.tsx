"use client";

import { Fragment, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Check } from "@phosphor-icons/react/Check";
import { Copy } from "@phosphor-icons/react/Copy";
import { DownloadSimple } from "@phosphor-icons/react/DownloadSimple";
import { ArrowClockwise } from "@phosphor-icons/react/ArrowClockwise";
import { ArrowRight } from "@phosphor-icons/react/ArrowRight";
import styles from "./astra-chat.module.css";

type Props = {
  text: string;
  truncated?: boolean;
  onRegenerate?: () => void;
  onContinue?: () => void;
};

type Segment = { type: "text"; value: string } | { type: "code"; value: string; language: string; unclosed: boolean };

function safeHref(value: string): string | null {
  try {
    const url = new URL(value, "https://astraai.pro");
    if (!["http:", "https:", "mailto:"].includes(url.protocol)) return null;
    return value;
  } catch {
    return null;
  }
}

function splitFences(value: string): Segment[] {
  const segments: Segment[] = [];
  const pattern = /```([\w#+.-]*)\s*\n([\s\S]*?)(```|$)/g;
  let cursor = 0;
  for (const match of value.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > cursor) segments.push({ type: "text", value: value.slice(cursor, index) });
    segments.push({
      type: "code",
      language: match[1] || "code",
      value: match[2].replace(/\s+$/, ""),
      unclosed: match[3] !== "```",
    });
    cursor = index + match[0].length;
  }
  if (cursor < value.length) segments.push({ type: "text", value: value.slice(cursor) });
  if (!segments.length) segments.push({ type: "text", value });
  return segments;
}

function inlineNodes(value: string, keyPrefix: string): ReactNode[] {
  const pattern = /(\*\*[^*\n]+\*\*|`[^`\n]+`|\[[^\]\n]+\]\([^\s)]+\)|\*[^*\n]+\*)/g;
  const nodes: ReactNode[] = [];
  let cursor = 0;
  let index = 0;
  for (const match of value.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > cursor) nodes.push(value.slice(cursor, start));
    const token = match[0];
    const key = `${keyPrefix}-${index++}`;
    if (token.startsWith("**")) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`")) {
      nodes.push(<code key={key} className={styles.inlineCode}>{token.slice(1, -1)}</code>);
    } else if (token.startsWith("[")) {
      const parts = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      const href = parts ? safeHref(parts[2]) : null;
      nodes.push(href ? <a key={key} href={href} target="_blank" rel="noreferrer">{parts?.[1]}</a> : token);
    } else {
      nodes.push(<em key={key}>{token.slice(1, -1)}</em>);
    }
    cursor = start + token.length;
  }
  if (cursor < value.length) nodes.push(value.slice(cursor));
  return nodes;
}

function isTableSeparator(line: string): boolean {
  return /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
}

function tableCells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function renderText(value: string, segmentIndex: number): ReactNode[] {
  const normalized = value
    .replace(/<\s*br\s*\/?>/gi, "\n")
    .replace(/<\s*\/p\s*>\s*<\s*p\s*>/gi, "\n\n")
    .replace(/<\s*\/?p\s*>/gi, "");
  const lines = normalized.replace(/\[CONTINUATION_REQUIRED\]\s*$/, "").split(/\r?\n/);
  const output: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i += 1;
      continue;
    }

    if (i + 1 < lines.length && line.includes("|") && isTableSeparator(lines[i + 1])) {
      const headers = tableCells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
        rows.push(tableCells(lines[i]));
        i += 1;
      }
      output.push(
        <div className={styles.markdownTableWrap} key={`table-${segmentIndex}-${i}`}>
          <table className={styles.markdownTable}>
            <thead><tr>{headers.map((cell, cellIndex) => <th key={cellIndex}>{inlineNodes(cell, `th-${segmentIndex}-${cellIndex}`)}</th>)}</tr></thead>
            <tbody>{rows.map((row, rowIndex) => <tr key={rowIndex}>{headers.map((_, cellIndex) => <td key={cellIndex}>{inlineNodes(row[cellIndex] ?? "", `td-${segmentIndex}-${rowIndex}-${cellIndex}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      );
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      const content = inlineNodes(heading[2], `heading-${segmentIndex}-${i}`);
      output.push(level === 1 ? <h2 key={i}>{content}</h2> : level === 2 ? <h3 key={i}>{content}</h3> : <h4 key={i}>{content}</h4>);
      i += 1;
      continue;
    }

    if (/^\s*[-*+]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*+]\s+/, ""));
        i += 1;
      }
      output.push(<ul key={`ul-${segmentIndex}-${i}`}>{items.map((item, itemIndex) => <li key={itemIndex}>{inlineNodes(item, `ul-${segmentIndex}-${itemIndex}`)}</li>)}</ul>);
      continue;
    }

    if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ""));
        i += 1;
      }
      output.push(<ol key={`ol-${segmentIndex}-${i}`}>{items.map((item, itemIndex) => <li key={itemIndex}>{inlineNodes(item, `ol-${segmentIndex}-${itemIndex}`)}</li>)}</ol>);
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const quote: string[] = [];
      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        quote.push(lines[i].replace(/^\s*>\s?/, ""));
        i += 1;
      }
      output.push(<blockquote key={`quote-${segmentIndex}-${i}`}>{inlineNodes(quote.join(" "), `quote-${segmentIndex}`)}</blockquote>);
      continue;
    }

    const paragraph: string[] = [line.trim()];
    i += 1;
    while (
      i < lines.length
      && lines[i].trim()
      && !/^(#{1,4})\s+/.test(lines[i])
      && !/^\s*[-*+]\s+/.test(lines[i])
      && !/^\s*\d+[.)]\s+/.test(lines[i])
      && !/^\s*>\s?/.test(lines[i])
      && !(i + 1 < lines.length && lines[i].includes("|") && isTableSeparator(lines[i + 1]))
    ) {
      paragraph.push(lines[i].trim());
      i += 1;
    }
    output.push(<p key={`p-${segmentIndex}-${i}`}>{inlineNodes(paragraph.join(" "), `p-${segmentIndex}-${i}`)}</p>);
  }
  return output;
}

function normalizeLanguageLabel(language: string): { label: string; explicitlyIncomplete: boolean } {
  const explicitlyIncomplete = /(?:-|_)incomplete$/i.test(language.trim());
  const label = language.trim().replace(/(?:-|_)incomplete$/i, "") || "code";
  return { label, explicitlyIncomplete };
}

function CodeBlock({ value, language, unclosed }: { value: string; language: string; unclosed: boolean }) {
  const [copied, setCopied] = useState(false);
  const normalized = normalizeLanguageLabel(language);
  const incomplete = unclosed || normalized.explicitlyIncomplete;

  async function copyCode() {
    await navigator.clipboard.writeText(value);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }

  function downloadCode() {
    const extensions: Record<string, string> = {
      javascript: "js", js: "js", typescript: "ts", ts: "ts", tsx: "tsx", jsx: "jsx",
      python: "py", py: "py", html: "html", css: "css", json: "json", bash: "sh", shell: "sh",
    };
    if (incomplete) return;
    const extension = extensions[normalized.label.toLowerCase()] ?? "txt";
    const blob = new Blob([value], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `astra-code.${extension}`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className={styles.codeBlock}>
      <header>
        <span>{normalized.label}{incomplete ? " · needs completion" : ""}</span>
        <div>
          <button type="button" onClick={downloadCode} disabled={incomplete} aria-label={incomplete ? "Incomplete code cannot be downloaded" : "Download code"}><DownloadSimple size={15} /> Download</button>
          <button type="button" onClick={() => void copyCode()} aria-label="Copy code">{copied ? <Check size={15} /> : <Copy size={15} />}{copied ? "Copied" : "Copy"}</button>
        </div>
      </header>
      {incomplete ? <div className={styles.incompleteCodeNotice} data-reason="incomplete legacy response">This code did not finish cleanly. Use Try again to generate a complete replacement.</div> : null}
      <pre><code>{value}</code></pre>
    </section>
  );
}

export function AstraMessage({ text, truncated = false, onRegenerate, onContinue }: Props) {
  const segments = useMemo(() => splitFences(text), [text]);
  const hasIncompleteCode = segments.some((segment) => segment.type === "code" && (segment.unclosed || normalizeLanguageLabel(segment.language).explicitlyIncomplete));
  const visibleTruncated = (truncated || text.includes("[CONTINUATION_REQUIRED]")) && !hasIncompleteCode;
  const [copied, setCopied] = useState(false);

  async function copyMessage() {
    await navigator.clipboard.writeText(text.replace(/\[CONTINUATION_REQUIRED\]\s*$/, ""));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className={styles.markdownMessage}>
      {segments.map((segment, index) => segment.type === "code"
        ? <CodeBlock key={`code-${index}`} value={segment.value} language={segment.language} unclosed={segment.unclosed} />
        : <Fragment key={`text-${index}`}>{renderText(segment.value, index)}</Fragment>)}
      <div className={styles.messageActions}>
        <button type="button" onClick={() => void copyMessage()}>{copied ? <Check size={14} /> : <Copy size={14} />}{copied ? "Copied" : "Copy"}</button>
        {onRegenerate ? <button type="button" onClick={onRegenerate}><ArrowClockwise size={14} /> Try again</button> : null}
        {visibleTruncated && onContinue ? <button type="button" className={styles.continueButton} onClick={onContinue}><ArrowRight size={14} /> Resume interrupted response</button> : null}
      </div>
    </div>
  );
}
