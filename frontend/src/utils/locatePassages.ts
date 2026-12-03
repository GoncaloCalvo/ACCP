/**
 * Find each conflict's quoted passage in the manuscript text, so the report
 * page can mark it in place.
 *
 * Matching mirrors the backend grounding check (`_passage_in_text` in
 * app/services/continuity_analysis_service.py): NFKC, curly quotes and dashes
 * folded to ASCII, whitespace collapsed, case-folded, and "..." in a quote
 * treated as an elision whose fragments must appear in order. It is
 * deliberately not fuzzy: a quote that only matches loosely is shown as
 * "not found" rather than pinned to the wrong sentence.
 */

const TYPOGRAPHY: Record<string, string> = {
  '‘': "'", '’': "'", '‚': "'", '‛': "'",
  '“': '"', '”': '"', '„': '"', '‟': '"',
  '–': '-', '—': '-', '−': '-',
};
/**
 * JS has no casefold(). After NFKC + toLowerCase, these are the folds where
 * Python's str.casefold() still differs for real-world text: without them a
 * German or Greek quote is "verified" by the backend but cannot be placed.
 * Pinned by the shared fixture tests/fixtures/passage_matching.json.
 */
const CASEFOLD: Record<string, string> = { 'ß': 'ss', 'ς': 'σ' };
const QUOTE_EDGES = /^[\s"']+|[\s"']+$/g;
const ELLIPSIS = /\.{3,}/;

interface Normalized {
  text: string;
  /** map[i] = index in the original string of normalized char i. */
  map: number[];
}

function normalize(source: string): Normalized {
  let text = '';
  const map: number[] = [];
  let index = 0;
  for (const ch of source) {
    const folded = ch
      .normalize('NFKC')
      .split('')
      .map((c) => TYPOGRAPHY[c] ?? c)
      .join('')
      .toLowerCase()
      .split('')
      .map((c) => CASEFOLD[c] ?? c)
      .join('');
    for (const out of folded) {
      if (/\s/.test(out)) {
        if (text.endsWith(' ')) continue;
        text += ' ';
      } else {
        text += out;
      }
      map.push(index);
    }
    index += ch.length;
  }
  return { text, map };
}

export interface TextRange {
  start: number;
  end: number;
}

/** Locate one passage in already-normalized text; null when absent. */
function findPassage(passage: string, hay: Normalized): TextRange | null {
  const fragments = normalize(passage)
    .text.split(ELLIPSIS)
    .map((f) => f.replace(QUOTE_EDGES, ''))
    .filter(Boolean);
  if (fragments.length === 0) return null;

  let pos = 0;
  let first = -1;
  let last = -1;
  for (const fragment of fragments) {
    const found = hay.text.indexOf(fragment, pos);
    if (found === -1) return null;
    if (first === -1) first = found;
    last = found + fragment.length - 1;
    pos = found + fragment.length;
  }
  const start = hay.map[first];
  const endChar = hay.map[last];
  if (start === undefined || endChar === undefined) return null;
  return { start, end: endChar + 1 };
}

/** Locate every passage. Result is index-aligned with `passages`. */
export function locatePassages(text: string, passages: string[]): (TextRange | null)[] {
  const hay = normalize(text);
  return passages.map((p) => findPassage(p, hay));
}

export interface Paragraph extends TextRange {
  /** 1-based, as shown in the ¶ gutter. */
  number: number;
}

/**
 * Split extracted text into paragraphs, keeping their offsets in the original.
 * Extraction collapses runs of blank lines to one, so a blank line is the
 * paragraph break; text with no blank lines at all (common in DOCX) falls back
 * to one paragraph per line.
 */
export function splitParagraphs(text: string): Paragraph[] {
  const separator = /\n\s*\n/.test(text) ? /\n\s*\n/g : /\n+/g;
  const out: Paragraph[] = [];
  let cursor = 0;
  const push = (from: number, to: number) => {
    const chunk = text.slice(from, to);
    const lead = chunk.length - chunk.trimStart().length;
    const trail = chunk.length - chunk.trimEnd().length;
    if (chunk.trim()) {
      out.push({ start: from + lead, end: to - trail, number: out.length + 1 });
    }
  };
  for (const match of text.matchAll(separator)) {
    push(cursor, match.index);
    cursor = match.index + match[0].length;
  }
  push(cursor, text.length);
  return out;
}
