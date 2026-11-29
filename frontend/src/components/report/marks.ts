import type { ConflictCard, Severity } from '@/types/api';
import type { TextRange } from '@utils/locatePassages';

/** A numbered conflict on the report page. `range` is null when its quote
 *  could not be found in the manuscript text. */
export interface Mark {
  id: number;
  conflict: ConflictCard;
  range: TextRange | null;
}

export const SEVERITIES: Severity[] = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'];

export const SEVERITY_RANK: Record<Severity, number> = {
  CRITICAL: 0,
  HIGH: 1,
  MEDIUM: 2,
  LOW: 3,
};

export const SEVERITY_LABEL: Record<Severity, string> = {
  CRITICAL: 'Critical',
  HIGH: 'High',
  MEDIUM: 'Medium',
  LOW: 'Low',
};

/**
 * Severity is drawn as the underline's style, not only its colour, so it
 * survives colour-blindness and greyscale printing:
 * double = critical, solid = high, dashed = medium, dotted = low.
 */
export const UNDERLINE: Record<Severity, string> = {
  CRITICAL: 'decoration-double decoration-1',
  HIGH: 'decoration-solid decoration-[1.5px]',
  MEDIUM: 'decoration-dashed decoration-[1.5px]',
  LOW: 'decoration-dotted decoration-[1.5px]',
};

/** The same line as a short legend swatch. */
export const SWATCH: Record<Severity, string> = {
  CRITICAL: 'border-b-4 border-double',
  HIGH: 'border-b-[1.5px] border-solid',
  MEDIUM: 'border-b-[1.5px] border-dashed',
  LOW: 'border-b-2 border-dotted',
};

export const CONFLICT_TYPE_LABEL: Record<ConflictCard['conflict_type'], string> = {
  DIRECT_CONTRADICTION: 'Direct contradiction',
  LOGICAL_INCONSISTENCY: 'Logical inconsistency',
  ORPHANED_REFERENCE: 'Orphaned reference',
  AMBIGUITY: 'Ambiguity',
  RETCON: 'Retcon',
};
