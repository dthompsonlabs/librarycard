import type { ReactNode } from "react";
import { useEffect, useLayoutEffect, useRef } from "react";
import { Link } from "react-router";

export function Page({ title, lead, actions, children }: { title: string; lead?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  useEffect(() => {
    document.title = `${title} | LibraryCard`;
  }, [title]);
  return (
    <>
      <div className="page-head">
        <div>
          <h1>{title}</h1>
          {lead && <p className="lead">{lead}</p>}
        </div>
        {actions && <div className="actions">{actions}</div>}
      </div>
      {children}
    </>
  );
}

export type Tone = "good" | "warn" | "bad" | "info" | "muted";
export const Status = ({ tone, children }: { tone: Tone; children: ReactNode }) => <span className={`status ${tone}`}>{children}</span>;

export function Problem({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div className="notice bad" role="alert">
      <p>{error.message}</p>
      {retry && <button type="button" onClick={retry}>Try again</button>}
    </div>
  );
}

export const Loading = ({ what }: { what: string }) => <p className="loading" role="status">Loading {what}</p>;

export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return <div className="empty"><h2>{title}</h2>{children}</div>;
}

export function Missing() {
  return (
    <Page title="Page not found" lead="There is nothing at this address.">
      <Link to="/">Go to the start</Link>
    </Page>
  );
}

/** A window over the page. The browser keeps focus inside it and returns focus when it closes. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null);
  // A layout effect closes the window before it leaves the page, which is when focus can still return.
  useLayoutEffect(() => {
    const dialog = box.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={box} className="dialog" aria-label={title} onClose={onClose} onCancel={onClose}>
      <div className="dialog-head">
        <h2>{title}</h2>
        <button type="button" onClick={onClose}>Close</button>
      </div>
      {children}
    </dialog>
  );
}

const formatter = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
export const when = (value: string) => formatter.format(new Date(value));
export const plural = (count: number, one: string, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;
