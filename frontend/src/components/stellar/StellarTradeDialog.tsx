import {useStudioSurface} from '../../studio/useStudioSurface';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {useRef, type CSSProperties, type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useStellarTheme} from './useStellarTheme';

/** Presentation and focus only; form state and submit handlers remain with each owner. */
export function StellarTradeDialog({label, onClose, legacyStyle, legacyBackdropStyle, children}: {
  label: string; onClose: () => void; legacyStyle: CSSProperties; legacyBackdropStyle?: CSSProperties; children: ReactNode;
}) {
  const surface=useStudioSurface();
  const stellar = useStellarTheme();
  const panel = useRef<HTMLDivElement>(null);
  useModalLayer(stellar, panel, onClose);
  useMobileBackLayer(stellar, onClose, 'stellar-trade-dialog');
  if (!stellar) return <><div onMouseDown={onClose} style={legacyBackdropStyle || {position:'fixed',inset:0,background:'var(--kite-europe-backdrop-soft, rgba(0,0,0,0.06))',zIndex:1100}}/>
    <div data-edition-blocked="true" style={legacyStyle}>{children}</div></>;
  return createPortal(<div {...surface} data-studio-portal={surface['data-edition']?'native-form':undefined} data-edition-blocked="true" className="st-modal-backdrop st-dialog-backdrop" onMouseDown={event => {if (event.target === event.currentTarget && surface['data-edition']!=='studio') onClose();}}>
    <div ref={panel} className="st-trade-dialog" data-dialog={label} role="dialog" aria-modal="true" aria-label={label} tabIndex={-1}>{children}</div>
  </div>, document.body);
}
