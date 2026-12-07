/**
 * Glossary Markdown: GitHub-flavoured entries with KaTeX maths, no raw HTML, and relative
 * `<id>.md` links rewritten to glossary routes. See documentation/design/frontend.md, Views (Glossary).
 */
import Link from "@mui/material/Link";
import "katex/dist/katex.min.css";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkMath from "remark-math";
import { glossaryHref } from "./GlossaryProvider";

const RELATIVE_ENTRY = /^([\w.-]+)\.md(?:#.*)?$/;
const REMARK = [remarkMath];
const REHYPE = [rehypeKatex];

/** Components that make links safe: a relative `<id>.md` goes to that entry, an external link opens in a new tab. */
function linkComponents(campaignId?: string, runId?: string): Components {
  return {
    a({ href = "", children }) {
      const entry = RELATIVE_ENTRY.exec(href);
      if (entry) return <Link href={glossaryHref(entry[1], campaignId, runId)}>{children}</Link>;
      return <Link href={href} target="_blank" rel="noopener noreferrer">{children}</Link>;
    },
  };
}

/**
 * Renders one glossary section's Markdown. Raw HTML is dropped (`skipHtml`), `$…$` / `$$…$$` are
 * KaTeX, and relative entry links stay inside the run's or campaign's glossary when `runId` or `campaignId` is given.
 */
export function GlossaryMarkdown({ text, campaignId, runId }: { text: string; campaignId?: string; runId?: string }) {
  return (
    <ReactMarkdown skipHtml remarkPlugins={REMARK} rehypePlugins={REHYPE} components={linkComponents(campaignId, runId)}>
      {text}
    </ReactMarkdown>
  );
}
