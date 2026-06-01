import { useEffect, useState } from 'react';
import { ruleService } from '@services/ruleService';
import type { Rule, RuleCreatePayload } from '@/types/api';

const RULE_TYPES = ['MECHANIC', 'CHARACTER', 'LORE'] as const;
type RuleType = (typeof RULE_TYPES)[number];

const INPUT_CLS =
  'w-full bg-slate-800 border border-slate-700 text-slate-100 placeholder:text-slate-500 ' +
  'text-sm rounded-md px-3 py-2 focus:outline-none focus:ring-1 focus:ring-violet-500 ' +
  'focus:border-violet-500 transition-colors disabled:opacity-50 disabled:cursor-not-allowed';

// ── RuleItem ──────────────────────────────────────────────────────────────────

function RuleItem({ rule, onDeleted }: { rule: Rule; onDeleted: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);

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

  return (
    <div className="group bg-slate-900 border border-slate-800 rounded-lg px-4 py-3 hover:border-slate-700 transition-colors">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <code className="font-mono text-xs text-violet-300 bg-slate-800 px-1.5 py-0.5 rounded border border-slate-700 inline-block max-w-full truncate">
            {rule.rule_key}
          </code>
          <div className="mt-1">
            <span className="inline-flex font-mono text-[10px] uppercase tracking-wider text-slate-500 border border-slate-700 rounded px-1.5 py-0.5">
              {rule.rule_type}
            </span>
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
            <button
              type="button"
              onClick={() => setConfirming(true)}
              aria-label={`Delete rule ${rule.rule_key}`}
              className="text-slate-600 hover:text-rose-400 opacity-0 group-hover:opacity-100 transition-all text-xs p-1 rounded"
            >
              ✕
            </button>
          )}
        </div>
      </div>
    </div>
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
  const [ruleType, setRuleType] = useState<RuleType>('CHARACTER');
  const [ruleText, setRuleText] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const keyInvalid = ruleKey.length > 0 && !/^[a-z][a-z0-9_]*$/.test(ruleKey);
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
          placeholder="e.g. character_hair_color"
          className={`${INPUT_CLS} font-mono text-xs${keyInvalid ? ' border-rose-500 focus:ring-rose-500' : ''}`}
          disabled={loading}
        />
        {keyInvalid && (
          <p className="text-[10px] text-rose-400 mt-1">
            Lowercase letters, digits, underscores only; must start with a letter.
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

  useEffect(() => {
    let cancelled = false;
    setLoading(true);

    ruleService
      .getByProject(projectId)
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
  }, [projectId]);

  const handleRuleAdded = (rule: Rule) => {
    setRules((prev) => [rule, ...prev]);
    setShowForm(false);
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
            No rules yet. Add one above.
          </p>
        ) : (
          rules.map((rule) => (
            <RuleItem
              key={rule.id}
              rule={rule}
              onDeleted={() => setRules((prev) => prev.filter((r) => r.id !== rule.id))}
            />
          ))
        )}
      </div>
    </div>
  );
}
