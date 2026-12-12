import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";
import { vi } from "vitest";

// Fixture times are on 2026-12-12 (UTC): freeze "now" there so clock labels do not gain a
// date when the suite runs on another day. Only Date is faked; timers stay real.
vi.useFakeTimers({ toFake: ["Date"] });
vi.setSystemTime(new Date("2026-12-12T16:00:00Z"));

// findBy*/waitFor: allow for a busy machine; a real failure still fails, only later.
configure({ asyncUtilTimeout: 3_000 });

// jsdom has no modal dialogs; this stand-in keeps the open/close/cancel contract.
if (typeof HTMLDialogElement !== "undefined" && !HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function close(this: HTMLDialogElement) {
    if (!this.open) return;
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
}
