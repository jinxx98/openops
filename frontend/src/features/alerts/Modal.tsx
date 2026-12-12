import { type ReactNode, useEffect, useId, useRef } from "react";

/** A native modal dialog: focus moves in on open (first field) and back to the opener on
 *  close; Escape and the browser's cancel gesture both close it. Mount it only when open. */
export function Modal({
  title,
  onClose,
  children,
  fallbackFocus,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Where focus goes if the opener no longer exists when the dialog closes. */
  fallbackFocus?: () => HTMLElement | null;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const fallback = useRef(fallbackFocus);
  useEffect(() => {
    fallback.current = fallbackFocus;
  });
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current!;
    const opener = document.activeElement as HTMLElement | null;
    dialog.showModal();
    dialog.querySelector<HTMLElement>("input, select, button")?.focus();
    return () => {
      dialog.close();
      if (opener?.isConnected) opener.focus();
      else fallback.current?.()?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className="oo-dialog"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          onClose();
        }
      }}
    >
      <h2 id={titleId} className="oo-h2">
        {title}
      </h2>
      {children}
    </dialog>
  );
}
