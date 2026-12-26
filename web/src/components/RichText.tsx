"use client";

import React from "react";

/**
 * Lightweight, strictly XSS-safe Markdown renderer for Genie chat responses.
 * Produces pure React elements (NEVER dangerouslySetInnerHTML) so untrusted
 * catalogue strings can never inject HTML, scripts, or event handlers.
 * Supports bold, italic, inline code, headings (#..####), horizontal rules,
 * ordered/unordered lists, and GFM Markdown tables.
 */
function renderInline(line: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  // Match **bold**, `code`, or *italic*
  const tokenRe = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let idx = 0;

  while ((match = tokenRe.exec(line)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(line.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      nodes.push(
        <strong key={`${keyPrefix}-b-${idx++}`} className="font-semibold text-charcoal">
          {token.slice(2, -2)}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code
          key={`${keyPrefix}-c-${idx++}`}
          className="px-1 py-0.5 rounded bg-sand/80 font-mono text-[12px] text-charcoal"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("*") && token.endsWith("*")) {
      nodes.push(
        <em key={`${keyPrefix}-i-${idx++}`} className="italic text-stoneMuted">
          {token.slice(1, -1)}
        </em>
      );
    }
    lastIndex = tokenRe.lastIndex;
  }

  if (lastIndex < line.length) {
    nodes.push(line.slice(lastIndex));
  }
  return nodes;
}

function splitTableRow(rawLine: string): string[] {
  let s = rawLine.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);

  const cells: string[] = [];
  let current = "";
  for (let i = 0; i < s.length; i++) {
    if (s[i] === "\\" && i + 1 < s.length && s[i + 1] === "|") {
      current += "|";
      i++;
    } else if (s[i] === "|") {
      cells.push(current.trim());
      current = "";
    } else {
      current += s[i];
    }
  }
  cells.push(current.trim());
  return cells;
}

function isTableDelimiterLine(rawLine: string): boolean {
  const trimmed = rawLine.trim();
  if (!trimmed.includes("|") || !trimmed.includes("-")) return false;
  const cells = splitTableRow(trimmed);
  if (cells.length === 0) return false;
  return cells.every((c) => /^:?-{2,}:?$/.test(c));
}

function parseTableAlignments(delimiterLine: string): Array<"left" | "center" | "right"> {
  return splitTableRow(delimiterLine).map((cell) => {
    const starts = cell.startsWith(":");
    const ends = cell.endsWith(":");
    if (starts && ends) return "center";
    if (ends) return "right";
    return "left";
  });
}

function alignClass(align: "left" | "center" | "right" | undefined): string {
  if (align === "right") return "text-right";
  if (align === "center") return "text-center";
  return "text-left";
}

export function RichText({ text, inverse = false }: { text: string; inverse?: boolean }) {
  if (!text) return null;
  if (inverse) {
    return <span className="whitespace-pre-wrap">{text}</span>;
  }

  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];
  let listOrdered = false;

  const flushList = (keyIdx: number) => {
    if (listItems.length === 0) return;
    const Tag = listOrdered ? "ol" : "ul";
    blocks.push(
      <Tag
        key={`list-${keyIdx}`}
        className={`my-1.5 space-y-1 pl-4 ${listOrdered ? "list-decimal" : "list-disc"}`}
      >
        {listItems.map((item, idx) => (
          <li key={`li-${keyIdx}-${idx}`} className="leading-relaxed">
            {renderInline(item, `li-${keyIdx}-${idx}`)}
          </li>
        ))}
      </Tag>
    );
    listItems = [];
  };

  for (let i = 0; i < lines.length; i++) {
    const rawLine = lines[i];
    const trimmed = rawLine.trim();

    // Detect GFM Markdown table: header row with '|' followed by delimiter row like '| --- | --- |'
    if (
      trimmed.includes("|") &&
      i + 1 < lines.length &&
      isTableDelimiterLine(lines[i + 1])
    ) {
      flushList(i);
      const headers = splitTableRow(rawLine);
      const alignments = parseTableAlignments(lines[i + 1]);
      const colCount = Math.max(headers.length, alignments.length);
      const bodyRows: string[][] = [];
      let j = i + 2;
      while (j < lines.length) {
        const nextTrimmed = lines[j].trim();
        if (!nextTrimmed || !nextTrimmed.includes("|") || isTableDelimiterLine(nextTrimmed)) {
          break;
        }
        bodyRows.push(splitTableRow(lines[j]));
        j++;
      }

      blocks.push(
        <div
          key={`tbl-wrap-${i}`}
          className="my-2 overflow-x-auto rounded-lg border border-borderWarm bg-surface"
        >
          <table className="w-full border-collapse text-xs">
            <thead className="bg-sand/70 border-b border-borderWarm">
              <tr>
                {Array.from({ length: colCount }).map((_, colIdx) => (
                  <th
                    key={`th-${i}-${colIdx}`}
                    className={`px-2.5 py-1.5 font-semibold text-charcoal whitespace-nowrap ${alignClass(alignments[colIdx])}`}
                  >
                    {renderInline(headers[colIdx] ?? "", `th-${i}-${colIdx}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-borderWarm/70">
              {bodyRows.map((row, rowIdx) => (
                <tr key={`tr-${i}-${rowIdx}`} className="odd:bg-surface even:bg-ivory/50">
                  {Array.from({ length: colCount }).map((_, colIdx) => (
                    <td
                      key={`td-${i}-${rowIdx}-${colIdx}`}
                      className={`px-2.5 py-1.5 text-charcoal align-top ${alignClass(alignments[colIdx])}`}
                    >
                      {renderInline(row[colIdx] ?? "", `td-${i}-${rowIdx}-${colIdx}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      i = j - 1;
      continue;
    }

    const bulletMatch = /^[-•*]\s+(.+)$/.exec(trimmed);
    const numMatch = /^\d+[.)]\s+(.+)$/.exec(trimmed);

    if (bulletMatch) {
      if (listItems.length > 0 && listOrdered) flushList(i);
      listOrdered = false;
      listItems.push(bulletMatch[1]);
      continue;
    }
    if (numMatch) {
      if (listItems.length > 0 && !listOrdered) flushList(i);
      listOrdered = true;
      listItems.push(numMatch[1]);
      continue;
    }

    flushList(i);
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (!trimmed) {
      blocks.push(<div key={`sp-${i}`} className="h-1.5" />);
    } else if (/^(?:-{3,}|\*{3,})$/.test(trimmed)) {
      blocks.push(<hr key={`hr-${i}`} className="my-2 border-borderWarm" />);
    } else if (headingMatch) {
      const level = headingMatch[1].length;
      const sizeCls = level <= 2 ? "text-[15px]" : "text-sm";
      blocks.push(
        <div key={`h-${i}`} className={`font-display font-bold ${sizeCls} text-charcoal mt-1.5`}>
          {renderInline(headingMatch[2], `h-${i}`)}
        </div>
      );
    } else {
      blocks.push(
        <p key={`p-${i}`} className="leading-relaxed">
          {renderInline(rawLine, `p-${i}`)}
        </p>
      );
    }
  }

  flushList(lines.length);
  return <div className="space-y-1">{blocks}</div>;
}
