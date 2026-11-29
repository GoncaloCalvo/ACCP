import { CONFLICT_TYPE_LABEL, SEVERITY_LABEL, SWATCH, type Mark } from './marks';

export interface MarkHandlers {
  activeId: number | null;
  stetIds: ReadonlySet<number>;
  copiedId: number | null;
  onSelect: (id: number) => void;
  onToggleStet: (id: number) => void;
  onCopy: (mark: Mark) => void;
}

/** The proofreader's insertion caret (‸). Drawn as SVG because neither
 *  Newsreader nor IBM Plex Mono has the glyph; the fallback renders as a dot. */
export function Caret({ className = '' }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 10 8"
      className={`inline-block h-[0.55em] w-[0.7em] align-baseline ${className}`}
    >
      <path d="M1 7.5 5 1l4 6.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** The circled number a copy editor writes beside a mark. */
export function MarkButton({
  mark,
  active,
  onSelect,
  label,
}: {
  mark: Mark;
  active: boolean;
  onSelect: (id: number) => void;
  label: string;
}) {
  return (
    <button
      type="button"
      onClick={() => onSelect(mark.id)}
      aria-label={label}
      aria-pressed={active}
      className={[
        'relative mx-[3px] inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded-full',
        'border-[1.5px] border-redpen p-0 align-[0.4em] indent-0 font-mono text-[11px] font-medium leading-none',
        'transition-colors after:absolute after:-inset-3 after:content-[""]',
        active ? 'bg-redpen text-sheet' : 'bg-transparent text-redpen',
      ].join(' ')}
    >
      {mark.id}
    </button>
  );
}

/**
 * One conflict's note. Built entirely from <span>s so it can sit inside a
 * manuscript <p>: from xl up it floats into the page margin beside its
 * passage (a Tufte-style sidenote); below that it drops in under the line.
 * `variant="list"` is the same note laid out as a block, for marks whose
 * quote could not be placed in the text.
 */
export function MarginNote({
  mark,
  handlers,
  variant,
}: {
  mark: Mark;
  handlers: MarkHandlers;
  variant: 'side' | 'list';
}) {
  const { conflict } = mark;
  const active = handlers.activeId === mark.id;
  const stet = handlers.stetIds.has(mark.id);

  const placement =
    variant === 'side'
      ? 'mb-6 mt-3 xl:float-right xl:clear-right xl:-mr-[340px] xl:mb-8 xl:mt-1.5 xl:w-[300px]'
      : 'py-6';

  return (
    <span
      id={`mark-${mark.id}`}
      className={`block scroll-mt-24 border-t border-line pt-3 indent-0 font-serif text-[15.5px] leading-normal text-ink ${placement}`}
    >
      <span className="mb-2.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
        <MarkButton
          mark={mark}
          active={active}
          onSelect={handlers.onSelect}
          label={`Select mark ${mark.id}`}
        />
        <span className="label text-redpen">{SEVERITY_LABEL[conflict.severity]}</span>
        <span aria-hidden="true" className={`inline-block w-[22px] border-redpen ${SWATCH[conflict.severity]}`} />
        <span className="label text-ink2">{CONFLICT_TYPE_LABEL[conflict.conflict_type] ?? conflict.conflict_type}</span>
        {variant === 'list' && conflict.offending_location && (
          <span className="label text-ink2">· {conflict.offending_location}</span>
        )}
      </span>

      {variant === 'list' && (
        <span
          className={`mb-3 block text-[19px] leading-normal underline underline-offset-[5px] decoration-[1.5px] decoration-dashed ${stet ? 'decoration-stet' : 'decoration-redpen'}`}
        >
          “{conflict.offending_passage}”
        </span>
      )}

      {stet ? (
        <span className="block italic text-ink2">
          Stet. Kept as written.{' '}
          <button type="button" className="text-action ml-2" onClick={() => handlers.onToggleStet(mark.id)}>
            Undo
          </button>
        </span>
      ) : (
        <>
          {(conflict.rule_key || conflict.rule_text) && (
            <span className="mb-2.5 block italic text-ink2">
              {conflict.rule_key && (
                <span className="mr-1.5 font-mono text-[11px] font-medium not-italic tracking-[0.06em] text-ink">
                  {conflict.rule_key}
                </span>
              )}
              {conflict.rule_text}
            </span>
          )}
          <span className="mb-2.5 block">{conflict.explanation}</span>
          <span className="block text-base italic leading-snug text-bluepen">
            <Caret className="mr-1.5" />
            <span className="sr-only">Suggested fix: </span>
            {conflict.suggested_fix}
          </span>
          <span className="mt-1 flex flex-wrap gap-x-5">
            <button type="button" className="text-action" onClick={() => handlers.onCopy(mark)}>
              {handlers.copiedId === mark.id ? 'Copied' : 'Copy fix'}
            </button>
            <button
              type="button"
              className="text-action"
              onClick={() => handlers.onToggleStet(mark.id)}
              title="Stet: leave the text as written and set this mark aside"
            >
              Stet
            </button>
          </span>
        </>
      )}
    </span>
  );
}
