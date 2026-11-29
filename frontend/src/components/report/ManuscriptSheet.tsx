import { Fragment, useMemo, type ReactNode } from 'react';
import type { Paragraph } from '@utils/locatePassages';
import { MarginNote, MarkButton, type MarkHandlers } from './MarginNote';
import { SEVERITY_LABEL, SEVERITY_RANK, UNDERLINE, type Mark } from './marks';

type PlacedMark = Mark & { range: NonNullable<Mark['range']> };

interface Anchor {
  paragraph: number;
  offset: number;
}

/** Where a mark's number and note go: the end of its passage, clamped into
 *  the last paragraph the passage touches. */
function anchorFor(mark: PlacedMark, paragraphs: Paragraph[]): Anchor | null {
  let anchor: Anchor | null = null;
  for (const p of paragraphs) {
    if (p.start < mark.range.end) anchor = { paragraph: p.number, offset: Math.min(mark.range.end, p.end) };
    else break;
  }
  return anchor;
}

function underlineClass(mark: PlacedMark, handlers: MarkHandlers): string {
  const stet = handlers.stetIds.has(mark.id);
  const active = handlers.activeId === mark.id && !stet;
  return [
    'underline underline-offset-[5px] [text-decoration-skip-ink:none] box-decoration-clone transition-colors',
    stet ? 'decoration-dotted decoration-[1.5px] decoration-stet' : `${UNDERLINE[mark.conflict.severity]} decoration-redpen`,
    active ? 'bg-redpen/[0.17]' : '',
  ].join(' ');
}

function renderParagraph(
  text: string,
  paragraph: Paragraph,
  marks: PlacedMark[],
  anchors: Map<number, Anchor>,
  handlers: MarkHandlers,
): ReactNode[] {
  const { start, end } = paragraph;
  const touching = marks.filter((m) => m.range.start < end && m.range.end > start);
  const anchored = marks.filter((m) => anchors.get(m.id)?.paragraph === paragraph.number);

  const cuts = new Set<number>([start, end]);
  for (const m of touching) {
    cuts.add(Math.max(start, m.range.start));
    cuts.add(Math.min(end, m.range.end));
  }
  for (const m of anchored) cuts.add(anchors.get(m.id)!.offset);
  const points = [...cuts].sort((a, b) => a - b);

  const out: ReactNode[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i]!;
    const b = points[i + 1]!;
    const piece = text.slice(a, b);
    // Where marks overlap, the most severe live one draws the line.
    const covering = touching
      .filter((m) => m.range.start <= a && m.range.end >= b)
      .sort(
        (x, y) =>
          Number(handlers.stetIds.has(x.id)) - Number(handlers.stetIds.has(y.id)) ||
          SEVERITY_RANK[x.conflict.severity] - SEVERITY_RANK[y.conflict.severity],
      );
    const top = covering[0];
    out.push(
      top ? (
        <span key={`s${a}`} className={underlineClass(top, handlers)}>
          {piece}
        </span>
      ) : (
        <Fragment key={`s${a}`}>{piece}</Fragment>
      ),
    );
    for (const m of anchored) {
      if (anchors.get(m.id)!.offset !== b) continue;
      out.push(
        <Fragment key={`m${m.id}`}>
          <MarkButton
            mark={m}
            active={handlers.activeId === m.id}
            onSelect={handlers.onSelect}
            label={`Mark ${m.id}, ${SEVERITY_LABEL[m.conflict.severity].toLowerCase()}`}
          />
          <MarginNote mark={m} handlers={handlers} variant="side" />
        </Fragment>,
      );
    }
  }
  return out;
}

/** The analysed text as a page, with each placed mark underlined in place
 *  and its note in the margin. */
export function ManuscriptSheet({
  text,
  paragraphs,
  marks,
  handlers,
}: {
  text: string;
  paragraphs: Paragraph[];
  marks: Mark[];
  handlers: MarkHandlers;
}) {
  const placed = useMemo(
    () => marks.filter((m): m is PlacedMark => m.range !== null),
    [marks],
  );
  const anchors = useMemo(() => {
    const map = new Map<number, Anchor>();
    for (const m of placed) {
      const a = anchorFor(m, paragraphs);
      if (a) map.set(m.id, a);
    }
    return map;
  }, [placed, paragraphs]);

  return (
    <div className="max-w-[620px] xl:mr-[340px]">
      {paragraphs.map((p, i) => (
        <p
          key={p.number}
          className={`relative m-0 font-serif text-[18px] leading-[1.72] text-ink [text-wrap:pretty] sm:text-[20px] ${i === 0 ? 'indent-0' : 'indent-[1.6em]'}`}
        >
          <span
            aria-hidden="true"
            className="absolute -left-[76px] top-[0.55em] hidden w-12 text-right indent-0 font-mono text-[11px] font-medium leading-none tracking-[0.04em] text-ink2 xl:block"
          >
            ¶{p.number}
          </span>
          {renderParagraph(text, p, placed, anchors, handlers)}
        </p>
      ))}
    </div>
  );
}
