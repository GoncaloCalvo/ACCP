/**
 * The small status mark used in every list (dashboard, manuscripts, reports).
 * Always paired with a word next to it — the dot is never the only signal.
 */
export type StatusTone = 'none' | 'busy' | 'ok' | 'marked' | 'failed';

const TONE: Record<StatusTone, string> = {
  none: 'border-[1.5px] border-faint',
  busy: 'bg-bluepen motion-safe:animate-pulse',
  ok: 'bg-ink',
  marked: 'bg-redpen',
  failed: 'border-[1.5px] border-redpen',
};

export function StatusDot({ tone }: { tone: StatusTone }) {
  return <span aria-hidden="true" className={`inline-block h-2 w-2 shrink-0 rounded-full ${TONE[tone]}`} />;
}
