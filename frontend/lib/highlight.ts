/**
 * Search snippets come from the backend as PLAIN text where the matches are
 * wrapped in ⟦ and ⟧ (see backend/apps/documents/search.py). Splitting on those
 * markers lets React render `<mark>` safely, without `dangerouslySetInnerHTML`.
 */
export type SnippetPart = { text: string; match: boolean };

const START = "⟦";
const END = "⟧";

export function parseSnippet(snippet: string): SnippetPart[] {
  const parts: SnippetPart[] = [];
  let rest = snippet;
  while (rest.length > 0) {
    const start = rest.indexOf(START);
    if (start < 0) {
      parts.push({ text: rest, match: false });
      break;
    }
    const end = rest.indexOf(END, start + 1);
    if (end < 0) {
      parts.push({ text: rest.replace(START, ""), match: false });
      break;
    }
    if (start > 0) parts.push({ text: rest.slice(0, start), match: false });
    parts.push({ text: rest.slice(start + 1, end), match: true });
    rest = rest.slice(end + 1);
  }
  return parts;
}
