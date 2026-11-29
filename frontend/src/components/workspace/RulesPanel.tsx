import { useEffect, useState, type FormEvent } from 'react';
import { ruleService } from '@services/ruleService';
import type { Rule, RuleCreatePayload, RuleUpdatePayload } from '@/types/api';

// Must match backend ALLOWED_RULE_TYPES (app/schemas/rule.py / MDD §3.5).
const RULE_TYPES = ['WORLD_STATE', 'CHARACTER_TRAIT', 'FACTION_BELIEF', 'MECHANIC'] as const;
type RuleType = (typeof RULE_TYPES)[number];

const RULE_TYPE_LABEL: Record<RuleType, string> = {
  WORLD_STATE: 'World state',
  CHARACTER_TRAIT: 'Character',
  FACTION_BELIEF: 'Faction',
  MECHANIC: 'Mechanic',
};
const typeLabel = (t: string) => RULE_TYPE_LABEL[t as RuleType] ?? t;

type ActiveFilter = 'ALL' | 'ACTIVE' | 'INACTIVE';

// Short codes like WS-014 or dotted keys like magic.source both work.
const KEY_PATTERN = /^[A-Za-z][A-Za-z0-9_.-]*$/;

// ── Rule row ───────────────────────────────────────────────────────────────────

function RuleRow({
  rule,
  onDeleted,
  onUpdated,
}: {
  rule: Rule;
  onDeleted: () => void;
  onUpdated: (rule: Rule) => void;
}) {
  const [mode, setMode] = useState<'view' | 'edit' | 'confirm-delete'>('view');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'That didn’t work. Try again.');
    } finally {
      setBusy(false);
    }
  };

  if (mode === 'edit') {
    return (
      <li className="border-t border-line py-5">
        <EditRuleForm
          rule={rule}
          onSaved={(updated) => {
            onUpdated(updated);
            setMode('view');
          }}
          onCancel={() => setMode('view')}
        />
      </li>
    );
  }

  return (
    <li className="border-t border-line py-5">
      <p className="m-0 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-mono text-[13px] font-medium text-ink">{rule.rule_key}</span>
        <span className="label text-ink2">{typeLabel(rule.rule_type)}</span>
        <span className="label text-ink2">P{rule.priority}</span>
        {!rule.is_active && <span className="label text-redpen">Off</span>}
      </p>
      <p className={`m-0 mt-2 font-serif text-[16px] leading-relaxed ${rule.is_active ? 'text-ink' : 'italic text-ink2'}`}>
        {rule.rule_text}
      </p>

      {mode === 'confirm-delete' ? (
        <p className="m-0 mt-1 flex flex-wrap items-center gap-x-5 font-serif text-[15px] italic text-ink2">
          Delete {rule.rule_key} for good?
          <button
            type="button"
            className="text-action text-redpen"
            disabled={busy}
            onClick={() => void run(async () => {
              await ruleService.delete(rule.project_id, rule.id);
              onDeleted();
            })}
          >
            {busy ? 'Deleting…' : 'Delete'}
          </button>
          <button type="button" className="text-action" onClick={() => setMode('view')} disabled={busy}>
            Keep
          </button>
        </p>
      ) : (
        <p className="m-0 mt-1 flex flex-wrap gap-x-5">
          <button type="button" className="text-action" onClick={() => setMode('edit')} aria-label={`Edit rule ${rule.rule_key}`}>
            Edit
          </button>
          <button
            type="button"
            className="text-action"
            disabled={busy}
            aria-label={`${rule.is_active ? 'Turn off' : 'Turn on'} rule ${rule.rule_key}`}
            onClick={() => void run(async () => {
              onUpdated(await ruleService.update(rule.project_id, rule.id, { is_active: !rule.is_active }));
            })}
          >
            {rule.is_active ? 'Turn off' : 'Turn on'}
          </button>
          <button
            type="button"
            className="text-action"
            onClick={() => setMode('confirm-delete')}
            aria-label={`Delete rule ${rule.rule_key}`}
          >
            Delete
          </button>
        </p>
      )}
      {error && <p role="alert" className="m-0 font-mono text-xs text-redpen">{error}</p>}
    </li>
  );
}

// ── Forms ──────────────────────────────────────────────────────────────────────

function TypeSelect({ id, value, onChange, disabled }: { id: string; value: RuleType; onChange: (t: RuleType) => void; disabled: boolean }) {
  return (
    <select
      id={id}
      value={value}
      onChange={(e) => onChange(e.target.value as RuleType)}
      className="field cursor-pointer font-mono text-[13px]"
      disabled={disabled}
    >
      {RULE_TYPES.map((t) => (
        <option key={t} value={t}>{RULE_TYPE_LABEL[t]}</option>
      ))}
    </select>
  );
}

function FormActions({ loading, canSubmit, submitLabel, busyLabel, onCancel }: {
  loading: boolean;
  canSubmit: boolean;
  submitLabel: string;
  busyLabel: string;
  onCancel: () => void;
}) {
  return (
    <div className="mt-5 flex flex-wrap gap-3">
      <button type="submit" className="btn-solid" disabled={loading || !canSubmit}>
        {loading ? busyLabel : submitLabel}
      </button>
      <button type="button" className="btn" onClick={onCancel} disabled={loading}>
        Cancel
      </button>
    </div>
  );
}

function EditRuleForm({ rule, onSaved, onCancel }: { rule: Rule; onSaved: (rule: Rule) => void; onCancel: () => void }) {
  const [ruleType, setRuleType] = useState<RuleType>(rule.rule_type as RuleType);
  const [ruleText, setRuleText] = useState(rule.rule_text);
  const [priority, setPriority] = useState(rule.priority);
  const [isActive, setIsActive] = useState(rule.is_active);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = ruleText.trim() !== '' && priority >= 1 && priority <= 100;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    try {
      const payload: RuleUpdatePayload = { rule_type: ruleType, rule_text: ruleText.trim(), priority, is_active: isActive };
      onSaved(await ruleService.update(rule.project_id, rule.id, payload));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not save the rule.');
    } finally {
      setLoading(false);
    }
  };

  const id = (name: string) => `edit-${name}-${rule.id}`;
  return (
    <form onSubmit={(e) => void handleSubmit(e)}>
      <p className="m-0 mb-4 flex items-baseline gap-3">
        <span className="font-mono text-[13px] font-medium">{rule.rule_key}</span>
        <span className="label text-bluepen">Editing</span>
      </p>
      <label htmlFor={id('type')} className="label mb-2 block text-ink2">Type</label>
      <TypeSelect id={id('type')} value={ruleType} onChange={setRuleType} disabled={loading} />

      <label htmlFor={id('text')} className="label mb-2 mt-4 block text-ink2">Rule</label>
      <textarea id={id('text')} value={ruleText} onChange={(e) => setRuleText(e.target.value)} rows={3} className="field resize-y" disabled={loading} />

      <div className="mt-4 flex flex-wrap items-end gap-5">
        <div className="w-28">
          <label htmlFor={id('priority')} className="label mb-2 block text-ink2">Priority</label>
          <input
            id={id('priority')}
            type="number"
            min={1}
            max={100}
            value={priority}
            onChange={(e) => setPriority(Number(e.target.value))}
            className="field font-mono text-[13px]"
            disabled={loading}
          />
        </div>
        <label className="flex min-h-[46px] cursor-pointer select-none items-center gap-2.5 font-mono text-[13px]">
          <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} disabled={loading} className="h-4 w-4 accent-[rgb(var(--ink))]" />
          Active
        </label>
      </div>

      {error && <p role="alert" className="m-0 mt-3 font-mono text-xs text-redpen">{error}</p>}
      <FormActions loading={loading} canSubmit={canSubmit} submitLabel="Save" busyLabel="Saving…" onCancel={onCancel} />
    </form>
  );
}

function AddRuleForm({ projectId, onAdded, onCancel }: { projectId: string; onAdded: (rule: Rule) => void; onCancel: () => void }) {
  const [ruleKey, setRuleKey] = useState('');
  const [ruleType, setRuleType] = useState<RuleType>('WORLD_STATE');
  const [ruleText, setRuleText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const keyInvalid = ruleKey.length > 0 && !KEY_PATTERN.test(ruleKey);
  const canSubmit = ruleKey.trim() !== '' && !keyInvalid && ruleText.trim() !== '';

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    try {
      const payload: RuleCreatePayload = { rule_key: ruleKey.trim(), rule_type: ruleType, rule_text: ruleText.trim() };
      onAdded(await ruleService.create(projectId, payload));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not add the rule.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="mb-6 border border-edge bg-sheet p-5">
      <p className="label m-0 mb-4 text-bluepen">New rule</p>
      <label htmlFor="add-rule-key" className="label mb-2 block text-ink2">Code</label>
      <input
        id="add-rule-key"
        type="text"
        value={ruleKey}
        onChange={(e) => setRuleKey(e.target.value)}
        placeholder="WS-014"
        aria-invalid={keyInvalid}
        aria-describedby={keyInvalid ? 'add-rule-key-error' : undefined}
        className={`field font-mono text-[13px] ${keyInvalid ? 'border-redpen' : ''}`}
        disabled={loading}
        autoFocus
      />
      {keyInvalid && (
        <p id="add-rule-key-error" className="m-0 mt-1.5 font-mono text-xs text-redpen">
          Start with a letter; then letters, digits, dots, dashes or underscores.
        </p>
      )}

      <label htmlFor="add-rule-type" className="label mb-2 mt-4 block text-ink2">Type</label>
      <TypeSelect id="add-rule-type" value={ruleType} onChange={setRuleType} disabled={loading} />

      <label htmlFor="add-rule-text" className="label mb-2 mt-4 block text-ink2">Rule</label>
      <textarea
        id="add-rule-text"
        value={ruleText}
        onChange={(e) => setRuleText(e.target.value)}
        placeholder="The Salt Road has been impassable since the Drowning of Ostra."
        rows={3}
        className="field resize-y"
        disabled={loading}
      />

      {error && <p role="alert" className="m-0 mt-3 font-mono text-xs text-redpen">{error}</p>}
      <FormActions loading={loading} canSubmit={canSubmit} submitLabel="Add rule" busyLabel="Adding…" onCancel={onCancel} />
    </form>
  );
}

// ── Panel ──────────────────────────────────────────────────────────────────────

/** The project's rules: the canon every manuscript is checked against. */
export function RulesPanel({ projectId }: { projectId: string }) {
  const [typeFilter, setTypeFilter] = useState('');
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>('ALL');
  const [showForm, setShowForm] = useState(false);
  // Results are tagged with the filter they were fetched for, so "loading" is
  // derived (tag differs from the current filter) rather than set in an effect.
  const filterKey = `${typeFilter}|${activeFilter}`;
  const [result, setResult] = useState<{ key: string; rules: Rule[]; error: string | null } | null>(null);

  useEffect(() => {
    let cancelled = false;
    const filters = {
      rule_type: typeFilter || undefined,
      is_active: activeFilter === 'ALL' ? undefined : activeFilter === 'ACTIVE',
    };
    ruleService
      .getByProject(projectId, filters)
      .then((rules) => {
        if (!cancelled) setResult({ key: filterKey, rules, error: null });
      })
      .catch((err: unknown) => {
        if (!cancelled) setResult({ key: filterKey, rules: [], error: err instanceof Error ? err.message : 'Could not load rules.' });
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, typeFilter, activeFilter, filterKey]);

  const loading = result?.key !== filterKey;
  const rules = result?.rules ?? [];
  const setRules = (update: (prev: Rule[]) => Rule[]) =>
    setResult((prev) => (prev ? { ...prev, rules: update(prev.rules) } : prev));
  const filtered = typeFilter !== '' || activeFilter !== 'ALL';

  return (
    <section aria-labelledby="rulebook-title">
      <div className="mb-5 flex items-end justify-between gap-4">
        <div>
          <p className="label m-0 mb-2 text-ink2">The rulebook</p>
          <h2 id="rulebook-title" className="m-0 font-serif text-[28px] font-medium leading-tight">
            Rules {!loading && <span className="font-mono text-[13px] font-normal text-ink2">{rules.length}</span>}
          </h2>
        </div>
        {!showForm && (
          <button type="button" className="btn" onClick={() => setShowForm(true)}>
            Add rule
          </button>
        )}
      </div>

      {showForm && (
        <AddRuleForm
          projectId={projectId}
          onAdded={(rule) => {
            setRules((prev) => [rule, ...prev]);
            setShowForm(false);
          }}
          onCancel={() => setShowForm(false)}
        />
      )}

      <div className="mb-2 grid grid-cols-2 gap-3">
        <label className="block">
          <span className="sr-only">Filter by type</span>
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="field cursor-pointer py-2 font-mono text-xs">
            <option value="">All types</option>
            {RULE_TYPES.map((t) => (
              <option key={t} value={t}>{RULE_TYPE_LABEL[t]}</option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="sr-only">Filter by state</span>
          <select value={activeFilter} onChange={(e) => setActiveFilter(e.target.value as ActiveFilter)} className="field cursor-pointer py-2 font-mono text-xs">
            <option value="ALL">On and off</option>
            <option value="ACTIVE">On only</option>
            <option value="INACTIVE">Off only</option>
          </select>
        </label>
      </div>

      {loading ? (
        <ul aria-hidden="true" className="m-0 list-none p-0">
          {Array.from({ length: 3 }).map((_, i) => (
            <li key={i} className="space-y-2.5 border-t border-line py-5">
              <div className="h-3 w-32 bg-line motion-safe:animate-pulse" />
              <div className="h-3 w-full bg-line motion-safe:animate-pulse" />
              <div className="h-3 w-2/3 bg-line motion-safe:animate-pulse" />
            </li>
          ))}
        </ul>
      ) : result?.error ? (
        <p role="alert" className="m-0 border-t border-line py-6 font-serif text-[16px] italic text-ink2">
          The rules couldn’t be loaded. {result.error}
        </p>
      ) : rules.length === 0 ? (
        <p className="m-0 border-t border-line py-6 font-serif text-[16px] italic leading-relaxed text-ink2">
          {filtered
            ? 'No rules match these filters.'
            : 'No rules yet. Write down what must stay true in this world: who lost which hand, what the magic can’t do, which roads are closed.'}
        </p>
      ) : (
        <ul className="m-0 list-none border-b border-line p-0">
          {rules.map((rule) => (
            <RuleRow
              key={rule.id}
              rule={rule}
              onDeleted={() => {
                setRules((prev) => prev.filter((r) => r.id !== rule.id));
                  }}
              onUpdated={(updated) => {
                setRules((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
                  }}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
