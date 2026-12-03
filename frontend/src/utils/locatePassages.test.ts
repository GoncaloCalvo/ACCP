import { describe, expect, it } from 'vitest';
import { locatePassages, splitParagraphs } from './locatePassages';
// Shared with the backend (tests/services/test_passage_matching_contract.py):
// both matchers must agree on every case.
import contract from '../../../tests/fixtures/passage_matching.json';

interface ContractCase {
  name: string;
  text: string;
  passage: string;
  found: boolean;
  span?: string;
}

describe('locatePassages: shared grounding contract', () => {
  it.each((contract.cases as ContractCase[]).map((c) => [c.name, c] as const))('%s', (_name, c) => {
    const [range] = locatePassages(c.text, [c.passage]);
    if (!c.found) {
      expect(range).toBeNull();
      return;
    }
    expect(range).not.toBeNull();
    expect(c.text.slice(range!.start, range!.end)).toBe(c.span);
  });
});

describe('locatePassages', () => {
  it('returns one result per passage, in order', () => {
    const text = 'One fish. Two fish. Red fish.';
    const ranges = locatePassages(text, ['red fish', 'blue fish', 'one fish']);
    expect(ranges.map((r) => (r ? text.slice(r.start, r.end) : null))).toEqual(['Red fish', null, 'One fish']);
  });
});

describe('splitParagraphs', () => {
  it('splits on blank lines and keeps offsets into the original', () => {
    const text = '  First para.\n\n\nSecond para.  \n\nThird.';
    const paras = splitParagraphs(text);
    expect(paras.map((p) => text.slice(p.start, p.end))).toEqual(['First para.', 'Second para.', 'Third.']);
    expect(paras.map((p) => p.number)).toEqual([1, 2, 3]);
  });

  it('falls back to one paragraph per line when there are no blank lines', () => {
    const text = 'Line one\nLine two\nLine three';
    expect(splitParagraphs(text).map((p) => text.slice(p.start, p.end))).toEqual(['Line one', 'Line two', 'Line three']);
  });
});
