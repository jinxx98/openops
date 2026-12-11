import { expect, test } from "vitest";
import { safeNext } from "./safeNext";

test.each([
  ["/servers/abc", "/servers/abc"],
  ["/servers?sort=name", "/servers?sort=name"],
  ["https://evil.example", "/"],
  ["//evil.example", "/"],
  ["/\\evil.example", "/"],
  ["javascript:alert(1)", "/"],
  ["", "/"],
  [null, "/"],
  ["/\t/evil.example", "/"],
  ["/\n/evil.example", "/"],
  ["/\r/evil.example", "/"],
  ["/ /evil.example", "/"],
  ["/\u0000x", "/"],
])("safeNext(%j) is %j", (value, expected) => {
  expect(safeNext(value)).toBe(expected);
});
