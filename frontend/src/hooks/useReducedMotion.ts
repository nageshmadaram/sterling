import { useEffect, useState } from 'react';

const preference = '(prefers-reduced-motion: reduce)';

function motionDisabled(media?: MediaQueryList): boolean {
  return !!media?.matches || (
    typeof document !== 'undefined' && document.documentElement.dataset.appearanceMotion === 'off'
  );
}

export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() => motionDisabled(
    typeof window === 'undefined' ? undefined : window.matchMedia?.(preference),
  ));

  useEffect(() => {
    const media = window.matchMedia?.(preference);
    const update = () => setReduced(motionDisabled(media));
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-appearance-motion'],
    });
    media?.addEventListener?.('change', update);
    update();
    return () => {
      observer.disconnect();
      media?.removeEventListener?.('change', update);
    };
  }, []);
  return reduced;
}
