import { useEffect, useState } from 'react';
import { ruleService } from '@services/ruleService';
import type { Rule, RuleCreatePayload, RuleUpdatePayload } from '@/types/api';

// Must match backend ALLOWED_RULE_TYPES (app/schemas/rule.py / MDD §3.5).
const RULE_TYPES = ['WORLD_STATE', 'CHARACTER_TRAIT', 'FACTION_BELIEF', 'MECHANIC'] as const;
type RuleType = (typeof RULE_TYPES)[number];

type ActiveFilter = 'ALL' | 'ACTIVE' | 'INACTIVE';

const INPUT_CLS =
  'w-full bg-slate-800 border border-slate-700 text-slate-100 placeholder:text-slate-500 ' +
  'text-sm rounded-md px-3 py-2 focus:outline-none focus:ring-1 focus:ring-violet-500 ' +
  'focus:border-violet-500 transition-colors disabled:opacity-50 disabled:cursor-not-allowed';

// ── RuleItem ──────────────────────────────────────────────────────────────────

function RuleItem({
  rule,
  onDeleted,
  onUpdated,
}: {
  rule: Rule;
  onDeleted: () => void;
  onUpdated: (rule: Rule) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [editing, setEditing] = useState(false);
  const [togglingActive, setTogglingActive] = useState(false);

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await ruleService.delete(rule.project_id, rule.id);
      onDeleted();
    } catch {
      setDeleting(false);
      setConfirming(false);
    }
  };

  const handleToggleActive = async () => {
    setTogglingActive(true);
    try {
      const updated = await ruleService.update(rule.project_id, rule.id, {
        is_active: !rule.is_active,
      });
      onUpdated(updated);
    } catch {
      // leave state unchanged on failure
    } finally {
      setTogglingActive(false);
    }
  };

  if (editing) {
    return (
      <EditRuleForm
        rule={rule}
        onSaved={(updated) => {
          onUpdated(updated);
          setEditing(false);
        }}
        onCancel={() => setEditing(false)}
      />
    );
  }

  return (
    <div
      className={`group bg-slate-900 border border-slate-800 rounded-lg px-4 py-3 hover:border-slate-700 transition-colors ${
        rule.is_active ? '' : 'opacity-60'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <code className="font-mono text-xs text-violet-300 bg-slate-800 px-1.5 py-0.5 rounded border border-slate-700 inline-block max-w-full truncate">
            {rule.rule_key}
          </code>
          <div className="mt-1 flex items-center gap-2 flex-wrap">
            <span className="inline-flex font-mono text-[10px] uppercase tracking-wider text-slate-500 border border-slate-700 rounded px-1.5 py-0.5">
              {rule.rule_type}
            </span>
            <span className="inline-flex font-mono text-[10px] uppercase tracking-wider text-slate-500 border border-slate-700 rounded px-1.5 py-0.5">
              P{rule.priority}
            </span>
            {!rule.is_active && (
              <span className="inline-flex font-mono text-[10px] uppercase tracking-wider text-amber-400/80 border border-amber-500/30 rounded px-1.5 py-0.5">
                Inactive
              </span>
            )}
          </div>
          {rule.rule_text && (
            <p className="text-xs text-slate-500 mt-1.5 leading-relaxed line-clamp-2">
              {rule.rule_text}
            </p>
          )}
        </div>

        <div className="shrink-0">
          {confirming ? (
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => void handleDelete()}
                disabled={deleting}
                className="text-[10px] text-rose-400 hover:text-rose-300 transition-colors disabled:opacity-50"
              >
                {deleting ? '…' : 'Confirm'}
              </button>
              <span className="text-slate-700 text-[10px]">|</span>
              <button
                type="button"
                onClick={() => setConfirming(false)}
                className="text-[10px] text-slate-500 hover:text-slate-300 transition-colors"
              >
                Cancel
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2 opacity-0 group-hover:opacity-100 transition-all">
              <button
                type="button"
                onClick={() => void handleToggleActive()}
                disabled={togglingActive}
                aria-label={`${rule.is_active ? 'Deactivate' : 'Activate'} rule ${rule.rule_key}`}
                className="text-[10px] text-slate-500 hover:text-slate-200 transition-colors disabled:opacity-50"
              >
                {togglingActive ? '…' : rule.is_active ? 'Disable' : 'Enable'}
              </button>
              <span className="text-slate-700 text-[10px]">|</span>
              <button
                type="button"
                onClick={() => setEditing(true)}
                aria-label={`Edit rule ${rule.rule_key}`}
                className="text-[10px] text-slate-500 hover:text-violet-300 transition-colors"
              >
                Edit
              </button>
              <button
                type="button"
                onClick={() => setConfirming(true)}
                aria-label={`Delete rule ${rule.rule_key}`}
                className="text-slate-600 hover:text-rose-400 transition-all text-xs p-1 rounded"
              >
                ✕
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── EditRuleForm ───────────────────────────────────────────────────────────────

function EditRuleForm({
  rule,
  onSaved,
  onCancel,
}: {
  rule: Rule;
  onSaved: (rule: Rule) => void;
  onCancel: () => void;
}) {
  const [ruleType, setRuleType] = useState<RuleType>(rule.rule_type as RuleType);
  const [ruleText, setRuleText] = useState(rule.rule_text);
  const [priority, setPriority] = useState(rule.priority);
  const [isActive, setIsActive] = useState(rule.is_active);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = ruleText.trim() !== '' && priority >= 1 && priority <= 100;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    try {
      const payload: RuleUpdatePayload = {
        rule_type: ruleType,
        rule_text: ruleText.trim(),
        priority,
        is_active: isActive,
      };
      const updated = await ruleService.update(rule.project_id, rule.id, payload);
      onSaved(updated);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update rule.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      className="bg-slate-900 border border-violet-700/40 rounded-lg px-4 py-3 space-y-3"
    >
      <div className="flex items-center justify-between">
        <code className="font-mono text-xs text-violet-300 truncate">{rule.rule_key}</code>
        <span className="text-[10px] text-slate-500 uppercase tracking-wider">Editing</span>
      </div>

      <div>
        <label
          htmlFor={`edit-rule-type-${rule.id}`}
          className="block text-[10px] font-medium text-slate-400 mb-1"
        >
          Rule Type
        </label>
        <select
          id={`edit-rule-type-${rule.id}`}
          value={ruleType}
          onChange={(e) => setRuleType(e.target.value as RuleType)}
          className={INPUT_CLS}
          disabled={loading}
        >
          {RULE_TYPES.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label
          htmlFor={`edit-rule-text-${rule.id}`}
          className="block text-[10px] font-medium text-slate-400 mb-1"
        >
          Description
        </label>
        <textarea
          id={`edit-rule-text-${rule.id}`}
          value={ruleText}
          onChange={(e) => setRuleText(e.target.value)}
          rows={3}
          className={`${INPUT_CLS} resize-none`}
          disabled={loading}
        />
      </div>

      <div className="flex items-center gap-3">
        <div className="flex-1">
          <label
            htmlFor={`edit-rule-priority-${rule.id}`}
            className="block text-[10px] font-medium text-slate-400 mb-1"
          >
            Priority (1–100)
          </label>
          <input
            id={`edit-rule-priority-${rule.id}`}
            type="number"
            min={1}
            max={100}
            value={priority}
            onChange={(e) => setPriority(Number(e.target.value))}
            className={INPUT_CLS}
            disabled={loading}
          />
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-300 mt-5 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={isActive}
            onChange={(e) => setIsActive(e.target.checked)}
            disabled={loading}
            className="accent-violet-500"
          />
          Active
        </label>
      </div>

      {error && (
        <p role="alert" className="text-[10px] text-rose-400">
          {error}
        </p>
      )}

      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={loading || !canSubmit}
          className="flex-1 h-9 bg-violet-600 hover:bg-violet-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-medium rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-900"
        >
          {loading ? 'Saving…' : 'Save Changes'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={loading}
          className="h-9 px-3 text-xs text-slate-400 hover:text-slate-100 transition-colors disabled:opacity-50"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

// ── AddRuleForm ────────────────────────────────────────────────────────────────

function AddRuleForm({
  projectId,
  onAdded,
  onCancel,
}: {
  projectId: string;
  onAdded: (rule: Rule) => void;
  onCancel: () => void;
}) {
  const [ruleKey, setRuleKey] = useState('');
  const [ruleType, setRuleType] = useState<RuleType>('WORLD_STATE');
  const [ruleText, setRuleText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const keyInvalid = ruleKey.length > 0 && !/^[a-z][a-z0-9_.]*$/.test(ruleKey);
  const canSubmit = ruleKey.trim() !== '' && !keyInvalid && ruleText.trim() !== '';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    try {
      const payload: RuleCreatePayload = {
        rule_key: ruleKey.trim(),
        rule_type: ruleType,
        rule_text: ruleText.trim(),
      };
      const rule = await ruleService.create(projectId, payload);
      onAdded(rule);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to add rule.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3">
      <div>
        <label
          htmlFor="add-rule-key"
          className="block text-[10px] font-medium text-slate-400 mb-1"
        >
          Rule Key
        </label>
        <input
          id="add-rule-key"
          type="text"
          value={ruleKey}
          onChange={(e) => setRuleKey(e.target.value)}
          placeholder="e.g. magic.source.is_dead_gods_blood"
          className={`${INPUT_CLS} font-mono text-xs${keyInvalid ? ' border-rose-500 focus:ring-rose-500' : ''}`}
          disabled={loading}
        />
        {keyInvalid && (
          <p className="text-[10px] text-rose-400 mt-1">
            Lowercase letters, digits, underscores, dots only; must start with a letter.
          </p>
        )}
      </div>

      <div>
        <label
          htmlFor="add-rule-type"
          className="block text-[10px] font-medium text-slate-400 mb-1"
        >
          Rule Type
        </label>
        <select
          id="add-rule-type"
          value={ruleType}
          onChange={(e) => setRuleType(e.target.value as RuleType)}
          className={INPUT_CLS}
          disabled={loading}
        >
          {RULE_TYPES.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label
          htmlFor="add-rule-text"
          className="block text-[10px] font-medium text-slate-400 mb-1"
        >
          Description
        </label>
        <textarea
          id="add-rule-text"
          value={ruleText}
          onChange={(e) => setRuleText(e.target.value)}
          placeholder="Describe what this rule enforces…"
          rows={3}
          className={`${INPUT_CLS} resize-none`}
          disabled={loading}
        />
      </div>

      {error && (
        <p role="alert" className="text-[10px] text-rose-400">
          {error}
        </p>
      )}

      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={loading || !canSubmit}
          className="flex-1 h-9 bg-violet-600 hover:bg-violet-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-medium rounded-md transition-colors focus:outline-none focus:ring-2 focus:ring-violet-500 focus:ring-offset-2 focus:ring-offset-slate-900"
        >
          {loading ? 'Adding…' : 'Add Rule'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={loading}
          className="h-9 px-3 text-xs text-slate-400 hover:text-slate-100 transition-colors disabled:opacity-50"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}

// ── FilterBar ──────────────────────────────────────────────────────────────────

function FilterBar({
  typeFilter,
  activeFilter,
  onTypeChange,
  onActiveChange,
}: {
  typeFilter: string;
  activeFilter: ActiveFilter;
  onTypeChange: (value: string) => void;
  onActiveChange: (value: ActiveFilter) => void;
}) {
  const selectCls =
    'bg-slate-800 border border-slate-700 text-slate-300 text-[11px] rounded-md px-2 py-1.5 ' +
    'focus:outline-none focus:ring-1 focus:ring-violet-500 focus:border-violet-500 transition-colors';

  return (
    <div className="flex items-center gap-2">
      <select
        aria-label="Filter by rule type"
        value={typeFilter}
        onChange={(e) => onTypeChange(e.target.value)}
        className={selectCls}
      >
        <option value="">All types</option>
        {RULE_TYPES.map((t) => (
          <option key={t} value={t}>
            {t}
          </option>
        ))}
      </select>
      <select
        aria-label="Filter by active state"
        value={activeFilter}
        onChange={(e) => onActiveChange(e.target.value as ActiveFilter)}
        className={selectCls}
      >
        <option value="ALL">All states</option>
        <option value="ACTIVE">Active</option>
        <option value="INACTIVE">Inactive</option>
      </select>
    </div>
  );
}

// ── Skeleton ───────────────────────────────────────────────────────────────────

function RulesListSkeleton() {
  return (
    <div className="space-y-2">
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="h-14 bg-slate-800 rounded-lg animate-pulse" />
      ))}
    </div>
  );
}

// ── RulesPanel ─────────────────────────────────────────────────────────────────

export function RulesPanel({ projectId }: { projectId: string }) {
  const [rules, setRules] = useState<Rule[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [typeFilter, setTypeFilter] = useState('');
  const [activeFilter, setActiveFilter] = useState<ActiveFilter>('ALL');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    const filters = {
      rule_type: typeFilter || undefined,
      is_active:
        activeFilter === 'ALL' ? undefined : activeFilter === 'ACTIVE',
    };

    ruleService
      .getByProject(projectId, filters)
      .then((data) => {
        if (!cancelled) {
          setRules(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [projectId, typeFilter, activeFilter]);

  const handleRuleAdded = (rule: Rule) => {
    setRules((prev) => [rule, ...prev]);
    setShowForm(false);
  };

  const handleRuleUpdated = (updated: Rule) => {
    setRules((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
  };

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="px-6 pt-6 pb-4 border-b border-slate-800 shrink-0">
        <p className="text-[10px] text-slate-500 uppercase tracking-widest mb-1">Rules Corpus</p>
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-100">Rules Inventory</h2>
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="text-xs font-medium text-violet-400 hover:text-violet-300 transition-colors"
          >
            {showForm ? 'Cancel' : '+ Add Rule'}
          </button>
        </div>
        <div className="mt-3">
          <FilterBar
            typeFilter={typeFilter}
            activeFilter={activeFilter}
            onTypeChange={setTypeFilter}
            onActiveChange={setActiveFilter}
          />
        </div>
      </div>

      {/* Inline add form */}
      {showForm && (
        <div className="px-4 py-4 border-b border-slate-800 bg-slate-800/30 shrink-0">
          <AddRuleForm
            projectId={projectId}
            onAdded={handleRuleAdded}
            onCancel={() => setShowForm(false)}
          />
        </div>
      )}

      {/* Rules list */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-2">
        {loading ? (
          <RulesListSkeleton />
        ) : rules.length === 0 ? (
          <p className="text-sm text-slate-500 text-center py-10">
            {typeFilter || activeFilter !== 'ALL'
              ? 'No rules match the current filters.'
              : 'No rules yet. Add one above.'}
          </p>
        ) : (
          rules.map((rule) => (
            <RuleItem
              key={rule.id}
              rule={rule}
              onDeleted={() => setRules((prev) => prev.filter((r) => r.id !== rule.id))}
              onUpdated={handleRuleUpdated}
            />
          ))
        )}
      </div>
    </div>
  );
}
