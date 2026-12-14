import { expect, test } from "vitest";
import { formatAge, formatBytes, formatRate } from "./format";

test.each([
  [null, "—"],
  [512, "512 B/s"],
  [1500, "1.5 kB/s"],
  [3_000_000, "3 MB/s"],
  [3_400_000_000, "3.4 GB/s"],
])("formatRate(%j) is %j", (value, expected) => expect(formatRate(value)).toBe(expected));

test.each([
  [536_870_912, "512 MiB"],
  [8 * 2 ** 30, "8 GiB"],
  [1536, "1.5 KiB"],
])("formatBytes(%j) is %j", (value, expected) => expect(formatBytes(value)).toBe(expected));

test("formatAge uses the largest sensible unit", () => {
  const now = Date.parse("2026-12-10T14:00:00Z");
  expect(formatAge("2026-12-10T13:59:54Z", now)).toBe("6 s ago");
  expect(formatAge("2026-12-10T13:56:00Z", now)).toBe("4 min ago");
  expect(formatAge(null, now)).toBe("never");
});
