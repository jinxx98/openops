import { expect, test } from "vitest";
import { ApiError } from "../../api/client";
import { clock, fieldErrors } from "./format";

test("a time today shows only the clock; another day adds the date", () => {
  const now = new Date("2026-12-12T16:00:00Z");
  expect(clock("2026-12-12T14:10:00Z", now)).toBe("14:10");
  const earlier = clock("2026-12-10T14:10:00Z", now);
  expect(earlier).toMatch(/14:10$/);
  expect(earlier).not.toBe("14:10");
});

test("a validation message without a field is kept for the form", () => {
  const error = new ApiError(422, {
    detail: "The request is not valid.",
    errors: [{ loc: ["body"], msg: "Value error, something odd", type: "value_error" }],
  });
  expect(fieldErrors(error)).toEqual({ fields: {}, form: "something odd" });
});
