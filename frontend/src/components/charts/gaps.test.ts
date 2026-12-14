import { expect, test } from "vitest";
import { withGaps } from "./gaps";

const at = (minute: number) => `2026-12-10T14:${String(minute).padStart(2, "0")}:00Z`;

test("converts times to numbers and keeps contiguous points", () => {
  const rows = withGaps(
    [
      { t: at(0), v: 1 },
      { t: at(1), v: 2 },
    ],
    60,
  );
  expect(rows.map((r) => r.v)).toEqual([1, 2]);
  expect(rows[0].x).toBe(Date.parse(at(0)));
});

test("inserts an empty point where samples are missing so lines break", () => {
  const rows = withGaps(
    [
      { t: at(0), v: 1 },
      { t: at(1), v: 2 },
      { t: at(10), v: 3 },
    ],
    60,
  );
  expect(rows.map((r) => r.v)).toEqual([1, 2, null, 3]);
  expect(rows[2].x).toBe(Date.parse(at(2)));
});

test("a single point and an empty series are kept as they are", () => {
  expect(withGaps([{ t: at(0), v: 5 }], 60)).toHaveLength(1);
  expect(withGaps([], 60)).toEqual([]);
});
