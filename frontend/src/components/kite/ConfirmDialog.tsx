import {useStudioSurface} from '../../studio/useStudioSurface';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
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
import { Glyph } from '../../art/glyphs/Glyph';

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
  const surface=useStudioSurface();
  const enhanced=useInterfaceGuidelines();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);

  const panelRef=useRef<HTMLDivElement>(null);
  useModalLayer(open,panelRef,onCancel);
  useMobileBackLayer(open,onCancel,'confirmation');
  if (!open) return null;

  return createPortal(
    <div
      {...surface}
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
              <Glyph name="alert" size={22} weight={1.8} />
            ) : (
              <Glyph name="alert-circle" size={22} weight={1.8} />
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
        {surface['data-edition']==='studio'&&<button type="button" className="su-confirm-close" aria-label="Close confirmation" onClick={onCancel}><Glyph name="close" size={18}/></button>}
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
