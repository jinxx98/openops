interface MeterProps {
  label: string;
  value: number | null | undefined;
  warnAt?: number;
  critAt?: number;
}

/** Usage bar. The number is always printed; colour only reinforces it. */
export function Meter({ label, value, warnAt = 80, critAt = 90 }: MeterProps) {
  if (value == null) return <span className="oo-meter oo-meter--empty">No data</span>;
  const rounded = Math.round(value);
  const tone = value >= critAt ? "crit" : value >= warnAt ? "warn" : "normal";
  return (
    <span className={`oo-meter oo-meter--${tone}`}>
      {/* The native element carries the value for assistive technology; the bar is visual. */}
      <meter className="oo-visually-hidden" aria-label={label} min={0} max={100} value={rounded} />
      <span className="oo-meter__track" aria-hidden="true">
        <span className="oo-meter__fill" style={{ width: `${Math.min(100, value)}%` }} />
      </span>
      <span className="oo-meter__value" aria-hidden="true">
        {rounded}%
      </span>
    </span>
  );
}
