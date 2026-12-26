"use client";

import React from "react";

/**
 * Lightweight, strictly XSS-safe Markdown renderer for Genie chat responses.
 * Produces pure React elements (NEVER dangerouslySetInnerHTML) so untrusted
 * catalogue strings can never inject HTML, scripts, or event handlers.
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

export function RichText({ text, inverse = false }: { text: string; inverse?: boolean }) {
  if (!text) return null;
  if (inverse) {
    return <span className="whitespace-pre-wrap">{text}</span>;
  }

  const lines = text.split("\n");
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

  lines.forEach((rawLine, i) => {
    const trimmed = rawLine.trim();
    const bulletMatch = /^[-•*]\s+(.+)$/.exec(trimmed);
    const numMatch = /^\d+[.)]\s+(.+)$/.exec(trimmed);

    if (bulletMatch) {
      if (listItems.length > 0 && listOrdered) flushList(i);
      listOrdered = false;
      listItems.push(bulletMatch[1]);
      return;
    }
    if (numMatch) {
      if (listItems.length > 0 && !listOrdered) flushList(i);
      listOrdered = true;
      listItems.push(numMatch[1]);
      return;
    }

    flushList(i);
    if (!trimmed) {
      blocks.push(<div key={`sp-${i}`} className="h-1.5" />);
    } else if (trimmed.startsWith("### ")) {
      blocks.push(
        <div key={`h3-${i}`} className="font-display font-bold text-sm text-charcoal mt-1.5">
          {renderInline(trimmed.slice(4), `h3-${i}`)}
        </div>
      );
    } else {
      blocks.push(
        <p key={`p-${i}`} className="leading-relaxed">
          {renderInline(rawLine, `p-${i}`)}
        </p>
      );
    }
  });

  flushList(lines.length);
  return <div className="space-y-1">{blocks}</div>;
}
