import { Pencil, Plus, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import {
  type Rule,
  type ServerSummary,
  useDeleteRule,
  useRules,
  useUpdateRule,
} from "../../api/queries";
import { ErrorState, Loading } from "../../components/States";
import { SeverityBadge } from "./badges";
import { describeCondition } from "./format";
import { Modal } from "./Modal";
import { RuleDialog } from "./RuleDialog";

type Editing = { mode: "new" } | { mode: "edit"; rule: Rule } | { mode: "delete"; rule: Rule };

export function RulesPanel({ servers }: { servers: ServerSummary[] }) {
  const rules = useRules();
  const update = useUpdateRule();
  const remove = useDeleteRule();
  const [editing, setEditing] = useState<Editing | null>(null);
  const names = new Map(servers.map((s) => [s.id, s.name]));
  const failure = update.error ?? remove.error;
  const newButton = useRef<HTMLButtonElement>(null);

  return (
    <section className="oo-panel" aria-labelledby="rules-h">
      <div className="oo-panel__head">
        <h2 id="rules-h" className="oo-h2">
          Alert rules
        </h2>
        <button
          ref={newButton}
          type="button"
          className="oo-button"
          onClick={() => setEditing({ mode: "new" })}
        >
          <Plus aria-hidden="true" size={14} /> New rule
        </button>
      </div>
      <p className="oo-sub">
        Built-in alerts are always on: a server offline (critical) and a service check failing twice
        in a row (warning). A rule for one server replaces the rules for all servers on that metric.
        Turning a rule off resolves its open alerts.
      </p>
      {failure && (
        <p role="alert" className="oo-alert oo-tone-crit">
          {failure.message}
        </p>
      )}
      {rules.isPending ? (
        <Loading label="Loading rules" />
      ) : rules.error ? (
        <ErrorState error={rules.error} onRetry={() => void rules.refetch()} />
      ) : (
        <div className="oo-table-wrap">
          <table className="oo-table">
            <caption className="oo-visually-hidden">Alert rules</caption>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Condition</th>
                <th scope="col">Scope</th>
                <th scope="col">Severity</th>
                <th scope="col">Enabled</th>
                <th scope="col">
                  <span className="oo-visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rules.data.map((rule) => (
                <tr key={rule.id} className={rule.enabled ? undefined : "is-stale"}>
                  <th scope="row">{rule.name}</th>
                  <td>{describeCondition(rule)}</td>
                  <td>
                    {rule.server_id
                      ? (names.get(rule.server_id) ?? "Unknown server")
                      : "All servers"}
                  </td>
                  <td>
                    <SeverityBadge severity={rule.severity} />
                  </td>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`${rule.name} enabled`}
                      checked={rule.enabled}
                      disabled={update.isPending}
                      onChange={() =>
                        update.mutate({ id: rule.id, patch: { enabled: !rule.enabled } })
                      }
                    />
                  </td>
                  <td className="oo-row-actions">
                    <button
                      type="button"
                      className="oo-icon-btn"
                      aria-label={`Edit ${rule.name}`}
                      onClick={() => setEditing({ mode: "edit", rule })}
                    >
                      <Pencil aria-hidden="true" size={14} />
                    </button>
                    <button
                      type="button"
                      className="oo-icon-btn"
                      aria-label={`Delete ${rule.name}`}
                      onClick={() => setEditing({ mode: "delete", rule })}
                    >
                      <Trash2 aria-hidden="true" size={14} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing?.mode === "new" && <RuleDialog servers={servers} onClose={() => setEditing(null)} />}
      {editing?.mode === "edit" && (
        <RuleDialog rule={editing.rule} servers={servers} onClose={() => setEditing(null)} />
      )}
      {editing?.mode === "delete" && (
        <Modal
          title={`Delete ${editing.rule.name}?`}
          onClose={() => setEditing(null)}
          fallbackFocus={() => newButton.current}
        >
          <p>Its open alerts will be resolved (“rule removed”). This cannot be undone.</p>
          <div className="oo-dialog__actions">
            <button type="button" className="oo-button" onClick={() => setEditing(null)}>
              Cancel
            </button>
            <button
              type="button"
              className="oo-button oo-button--danger"
              disabled={remove.isPending}
              onClick={() => remove.mutate(editing.rule.id, { onSettled: () => setEditing(null) })}
            >
              Delete rule
            </button>
          </div>
        </Modal>
      )}
    </section>
  );
}
