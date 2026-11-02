import {useInterfaceGuidelines} from '../../appearance/store';
import {useModalLayer} from '../../hooks/useModalLayer';
/**
 * ConfirmDialog — a beautiful custom confirm overlay that replaces window.confirm().
 *
 * Usage (hook-based, zero prop drilling):
 *   const confirm = useConfirm();
 *   await confirm({ title: 'Remove account?', body: '…', danger: true });
 *
 * Usage (standalone component):
 *   <ConfirmDialog
 *     open={open}
 *     title="Remove account?"
 *     body="This cannot be undone."
 *     confirmLabel="Remove"
 *     danger
 *     onConfirm={() => doDelete()}
 *     onCancel={() => setOpen(false)}
 *   />
 */
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

/* ── Types ────────────────────────────────────────────────────────────────── */
export interface ConfirmOptions {
  title: string;
  body?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
}

interface ConfirmDialogProps extends ConfirmOptions {
  open: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

/* ── Standalone component ─────────────────────────────────────────────────── */
export function ConfirmDialog({
  open, title, body, confirmLabel = 'Confirm', cancelLabel = 'Cancel',
  danger = false, onConfirm, onCancel,
}: ConfirmDialogProps) {
  const enhanced=useInterfaceGuidelines();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);

  const panelRef=useRef<HTMLDivElement>(null);
  useModalLayer(open,panelRef,onCancel);
  if (!open) return null;

  return createPortal(
    <div
      className="cdlg-overlay"
      role="presentation"
      aria-modal={enhanced ? undefined : true}
      onClick={(e) => { if (e.target === e.currentTarget) onCancel(); }}
    >
      <div
        ref={panelRef}
        tabIndex={-1}
        className={`cdlg-panel${danger ? ' cdlg-panel--danger' : ''}`}
        style={{ maxHeight: 'calc(100dvh - 32px)', overflowY: 'auto' }}
        role="alertdialog"
        aria-modal={enhanced ? true : undefined}
        aria-labelledby="cdlg-title"
        aria-describedby={body ? 'cdlg-body' : undefined}
      >
        {/* Icon */}
        <div className={`cdlg-icon${danger ? ' cdlg-icon--danger' : ''}`} aria-hidden="true">
          {danger
            ? (
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z"/>
                <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
              </svg>
            ) : (
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
              </svg>
            )
          }
        </div>

        {/* Text */}
        <div className="cdlg-content">
          <h2 id="cdlg-title" className="cdlg-title">{title}</h2>
          {body && <p id="cdlg-body" className="cdlg-body" style={{ whiteSpace: 'pre-line', maxHeight: '55dvh', overflowY: 'auto', color: 'var(--k-text)', textAlign: 'left' }}>{body}</p>}
        </div>

        {/* Actions */}
        <div className="cdlg-actions">
          <button
            ref={cancelRef}
            className="cdlg-btn cdlg-btn-cancel"
            style={{ color: 'var(--k-ink-4)' }}
            onClick={onCancel}
          >
            {cancelLabel}
          </button>
          <button
            ref={confirmRef}
            className={`cdlg-btn cdlg-btn-confirm${danger ? ' cdlg-btn-confirm--danger' : ''}`}
            style={danger ? undefined : { color: 'var(--k-text)' }}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/* ── Context-based hook (global singleton, no prop drilling) ──────────────── */
type Resolver = (confirmed: boolean) => void;

interface ConfirmCtx {
  confirm: (opts: ConfirmOptions) => Promise<boolean>;
}

const Ctx = createContext<ConfirmCtx>({ confirm: () => Promise.resolve(false) });

export function useConfirm() {
  return useContext(Ctx).confirm;
}

export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<(ConfirmOptions & { open: boolean }) | null>(null);
  const resolver = useRef<Resolver | null>(null);

  const confirm = useCallback((opts: ConfirmOptions): Promise<boolean> => {
    return new Promise((resolve) => {
      resolver.current = resolve;
      setState({ ...opts, open: true });
    });
  }, []);

  const handleConfirm = () => {
    setState(null);
    resolver.current?.(true);
  };
  const handleCancel = () => {
    setState(null);
    resolver.current?.(false);
  };

  return (
    <Ctx.Provider value={{ confirm }}>
      {children}
      {state && (
        <ConfirmDialog
          {...state}
          onConfirm={handleConfirm}
          onCancel={handleCancel}
        />
      )}
    </Ctx.Provider>
  );
}
