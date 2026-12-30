import { formatInstrumentText } from '../../lib/instrument';
import { useEffect,useLayoutEffect } from 'react';
import {useStudioSurface} from '../../studio/useStudioSurface';
import {createStudioPortal as createPortal} from '../../studio/StudioPortal';
import { useKiteOrderUpdates, useKiteStatus } from '../../hooks/useKite';
import { useKiteNotifications, notifyOrder, type KiteNotif, type NotifKind } from '../../store/useKiteNotifications';
import { Button, Toast, ToastStack, type ToastTone } from '../../sdl/components';

// Kite's colour language mapped to SDL tones: complete=success, rejected=critical,
// open/pending=warning, placed/cancelled=info.
const TONE: Record<NotifKind, ToastTone> = {
  placed: 'info', open: 'warning', complete: 'success', cancelled: 'neutral', rejected: 'critical', error: 'critical', info: 'info',
};

function statusToKind(status: string): NotifKind {
  const s = (status || '').toUpperCase();
  if (s.includes('REJECT')) return 'rejected';
  if (s.includes('CANCEL')) return 'cancelled';
  if (s.includes('COMPLETE')) return 'complete';
  if (s.includes('OPEN') || s.includes('TRIGGER') || s.includes('PENDING') || s.includes('RECEIVED')) return 'open';
  return 'info';
}

const TITLE: Record<NotifKind, string> = {
  placed: 'Order placed', open: 'Order awaiting execution', complete: 'Order completed',
  cancelled: 'Order cancelled', rejected: 'Order rejected', error: 'Order status uncertain', info: 'Order update',
};

// Live order postbacks (Kite -> stream WS) -> notification store. Active whenever the
// broker session is connected.
function OrderUpdateBridge() {
  const { data: status } = useKiteStatus();
  const live = !!status?.connected;
  const update = useKiteOrderUpdates(live);
  useEffect(() => {
    if (!update) return;
    const kind = statusToKind(update.status || '');
    const side = (update.transaction_type || '').toUpperCase();
    const verb = kind === 'complete' ? 'is complete' : kind === 'cancelled' ? 'is cancelled'
      : kind === 'rejected' ? 'is rejected' : kind === 'open' ? 'is open' : 'updated';
    notifyOrder({
      kind, title: TITLE[kind],
      message: `${side ? side + ' ' : ''}${update.tradingsymbol ?? 'Order'} ${verb}. Broker status: ${update.status || 'not provided'}.`, 
      orderId: update.order_id,
    });
  }, [update]);
  return null;
}

function OrderToast({ n }: { n: KiteNotif }) {
  const dismiss = useKiteNotifications((s) => s.dismiss);
  const surface=useStudioSurface();
  const settings=!!surface['data-edition']&&n.context==='settings';
  const history = n.context === 'history';
  const needsReview = n.kind === 'rejected' || n.kind === 'error';
  useEffect(() => {
    // Failed or uncertain orders require acknowledgement, not a vanishing toast.
    if (needsReview) return;
    const t = window.setTimeout(() => dismiss(n.id), 8000);
    return () => window.clearTimeout(t);
  }, [n.id, needsReview, dismiss]);
  const time = new Date(n.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  return (
    <Toast className="kite-notice kite-notification-toast" data-kind={n.kind} data-context={n.context} tone={TONE[n.kind] ?? 'info'}
      title={n.title} onDismiss={() => dismiss(n.id)} dismissLabel={`Dismiss ${n.title} notification`}
      meta={n.orderId ? `${time} · Order ${n.orderId}` : time}
      actions={history ? undefined : <Button variant="tertiary" size="compact"
        onClick={() => window.dispatchEvent(new CustomEvent('kite-nav-click', { detail: settings?'connect':'orders' }))}>{settings?'Open settings':'Open Orders'}</Button>}>
      {formatInstrumentText(n.message)}
      {needsReview && !history && <><br />{settings?'Settings were not confirmed saved.':'Check the order status before placing another: a failed request does not prove no order was placed.'}</>}
    </Toast>
  );
}

// Stack of order toasts: bottom-right on desktop, above the tab bar on phones.
export function KiteNotifications() {
  const surface=useStudioSurface();
  useLayoutEffect(()=>{
    if(!surface['data-edition'])return;
    const stack=document.querySelector<HTMLElement>('.kite-notification-stack[data-edition="studio"]');if(!stack)return;
    const original=stack.style.bottom;let observed:Element|null=null;
    const size=typeof ResizeObserver==='undefined'?null:new ResizeObserver(()=>update());
    function update(){
      const bar=document.querySelector<HTMLElement>('#settings-draft-bar[data-edition="studio"]');
      if(bar!==observed){size?.disconnect();observed=bar;if(bar)size?.observe(bar);}
      const clearance=bar?Math.max(16,innerHeight-bar.getBoundingClientRect().top+16):null;
      stack!.style.bottom=clearance===null?original:`${clearance}px`;
      if(clearance===null)stack!.style.removeProperty('--su-toast-clearance');else stack!.style.setProperty('--su-toast-clearance',`${clearance}px`);
    }
    const roots=new MutationObserver(update);roots.observe(document.body,{childList:true});window.addEventListener('resize',update);update();
    return()=>{roots.disconnect();size?.disconnect();window.removeEventListener('resize',update);stack.style.bottom=original;stack.style.removeProperty('--su-toast-clearance');};
  },[surface['data-edition']]);
  const items = useKiteNotifications((s) => s.items);
  return (
    <>
      <OrderUpdateBridge />
      {createPortal(
        <ToastStack {...surface} data-studio-portal={surface['data-edition']?'true':undefined} className="kite-notification-stack" label="Kite order notifications" tabIndex={items.length ? 0 : -1}>
          {items.map((n) => <OrderToast key={n.id} n={n} />)}
        </ToastStack>,
        document.body,
      )}
    </>
  );
}

export default KiteNotifications;
