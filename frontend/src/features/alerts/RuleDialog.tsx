import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  type Rule,
  type RuleInput,
  type ServerSummary,
  useCreateRule,
  useUpdateRule,
} from "../../api/queries";
import { METRICS, type Metric, type RuleField, fieldErrors, unitOf } from "./format";

const NUMBERS = ["threshold", "clear_threshold", "for_samples"] as const;
const LABELS: Record<RuleField, string> = {
  name: "Name",
  metric: "Metric",
  operator: "Condition",
  threshold: "Threshold",
  clear_threshold: "Clears at",
  for_samples: "Consecutive samples",
  severity: "Severity",
  server_id: "Servers",
  mount: "Mount",
  enabled: "Enabled",
};

/** Empty or non-numeric values never reach the API (Number("") would be 0). */
function localErrors(d: Draft): Partial<Record<RuleField, string>> {
  const errors: Partial<Record<RuleField, string>> = {};
  for (const key of NUMBERS) {
    const value = d[key].trim();
    if (value === "" || !Number.isFinite(Number(value))) errors[key] = "Enter a number.";
  }
  return errors;
}
import { Modal } from "./Modal";

type Draft = Record<Exclude<RuleField, "enabled">, string> & { enabled: boolean };

const NEW: Draft = {
  name: "",
  metric: "cpu_pct",
  operator: ">",
  threshold: "90",
  clear_threshold: "80",
  for_samples: "3",
  severity: "warning",
  server_id: "",
  mount: "",
  enabled: true,
};

function toDraft(rule: Rule): Draft {
  return {
    name: rule.name,
    metric: rule.metric,
    operator: rule.operator,
    threshold: String(rule.threshold),
    clear_threshold: String(rule.clear_threshold),
    for_samples: String(rule.for_samples),
    severity: rule.severity,
    server_id: rule.server_id ?? "",
    mount: rule.mount ?? "",
    enabled: rule.enabled,
  };
}

function toInput(d: Draft): RuleInput {
  return {
    name: d.name,
    metric: d.metric as Metric,
    operator: d.operator as RuleInput["operator"],
    threshold: Number(d.threshold),
    clear_threshold: Number(d.clear_threshold),
    for_samples: Number(d.for_samples),
    severity: d.severity as RuleInput["severity"],
    server_id: d.server_id || null,
    mount: d.metric === "disk_pct" && d.mount.trim() ? d.mount.trim() : null,
    enabled: d.enabled,
  };
}

export function RuleDialog({
  rule,
  servers,
  onClose,
}: {
  /** The rule to edit; undefined for a new one. */
  rule?: Rule;
  servers: ServerSummary[];
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(rule ? toDraft(rule) : NEW);
  const [local, setLocal] = useState<Partial<Record<RuleField, string>>>({});
  const [attempt, setAttempt] = useState(0);
  const formRef = useRef<HTMLFormElement>(null);
  const create = useCreateRule();
  const update = useUpdateRule();
  const pending = create.isPending || update.isPending;
  const error = create.error ?? update.error;
  const fromApi = error ? fieldErrors(error) : { fields: {}, form: undefined };
  const fields = { ...fromApi.fields, ...local };
  const form = fromApi.form;
  const invalid = (Object.keys(fields) as RuleField[]).filter((k) => fields[k]);

  // After each failed attempt (local or from the API), move to the first field to fix.
  useEffect(() => {
    if (attempt) formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [attempt]);
  const set = (key: keyof Draft) => (value: string | boolean) =>
    setDraft((d) => ({ ...d, [key]: value }));
  const unit = unitOf(draft.metric as Metric);

  function submit(event: FormEvent) {
    event.preventDefault();
    const problems = localErrors(draft);
    setLocal(problems);
    if (Object.keys(problems).length) {
      setAttempt((n) => n + 1);
      return;
    }
    create.reset();
    update.reset();
    const body = toInput(draft);
    const after = { onSuccess: onClose, onError: () => setAttempt((n) => n + 1) };
    if (rule) update.mutate({ id: rule.id, patch: body }, after);
    else create.mutate(body, after);
  }

  function field(key: RuleField, label: string, input: (props: FieldProps) => React.ReactNode) {
    const id = `rule-${key}`;
    const message = fields[key];
    return (
      <div className="oo-field">
        <label htmlFor={id}>{label}</label>
        {input({
          id,
          "aria-invalid": message ? true : undefined,
          "aria-describedby": message ? `${id}-error` : undefined,
        })}
        {message && (
          <p id={`${id}-error`} className="oo-field__error">
            {message}
          </p>
        )}
      </div>
    );
  }

  const text =
    (key: keyof Draft, type = "text") =>
    (props: FieldProps) => (
      <input
        {...props}
        type={type}
        inputMode={type === "number" ? "decimal" : undefined}
        value={draft[key] as string}
        onChange={(e) => set(key)(e.target.value)}
      />
    );
  const choice =
    (key: keyof Draft, options: { id: string; label: string }[]) => (props: FieldProps) => (
      <select {...props} value={draft[key] as string} onChange={(e) => set(key)(e.target.value)}>
        {options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.label}
          </option>
        ))}
      </select>
    );

  return (
    <Modal title={rule ? `Edit ${rule.name}` : "New alert rule"} onClose={onClose}>
      <form ref={formRef} onSubmit={submit} noValidate>
        <div role="alert">
          {form ? (
            <p className="oo-alert oo-tone-crit">{form}</p>
          ) : invalid.length ? (
            <p className="oo-alert oo-tone-crit">
              Check the highlighted field{invalid.length === 1 ? "" : "s"}:{" "}
              {invalid.map((k) => LABELS[k]).join(", ")}.
            </p>
          ) : null}
        </div>
        {rule && (
          <p className="oo-sub">
            When you save changes other than the name, the open alerts of this rule will be resolved
            (“rule changed”); they open again if the new rule still applies.
          </p>
        )}
        {field("name", "Name", text("name"))}
        <div className="oo-form-row">
          {field("metric", "Metric", choice("metric", METRICS))}
          {draft.metric === "disk_pct" &&
            field("mount", "Mount (empty: every mount)", text("mount"))}
        </div>
        <div className="oo-form-row">
          {field(
            "operator",
            "Condition",
            choice("operator", [
              { id: ">", label: "above (>)" },
              { id: "<", label: "below (<)" },
            ]),
          )}
          {field("threshold", `Threshold (${unit})`, text("threshold", "number"))}
          {field("clear_threshold", `Clears at (${unit})`, text("clear_threshold", "number"))}
        </div>
        <div className="oo-form-row">
          {field("for_samples", "Consecutive samples", text("for_samples", "number"))}
          {field(
            "severity",
            "Severity",
            choice("severity", [
              { id: "warning", label: "Warning" },
              { id: "critical", label: "Critical" },
            ]),
          )}
          {field(
            "server_id",
            "Servers",
            choice("server_id", [
              { id: "", label: "All servers" },
              ...servers.map((s) => ({ id: s.id, label: s.name })),
            ]),
          )}
        </div>
        <label className="oo-check">
          <input
            type="checkbox"
            checked={draft.enabled}
            onChange={(e) => set("enabled")(e.target.checked)}
          />
          Enabled
        </label>
        <div className="oo-dialog__actions">
          <button type="button" className="oo-button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="oo-button oo-button--primary" disabled={pending}>
            {rule ? "Save changes" : "Create rule"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

type FieldProps = {
  id: string;
  "aria-invalid"?: true;
  "aria-describedby"?: string;
};
