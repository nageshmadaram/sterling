/* Isolated Space/Echo viewport policy. User zoom preference is kept in
 * each owner's TV/Radio extras, not shared with KITE or the parent app. */
(() => {
  'use strict';
  let allowZoom = false;
  const isMobile = () => typeof window.matchMedia === 'function'
    && window.matchMedia('(max-width: 1023px)').matches;
  const viewport = document.querySelector?.('meta[name="viewport"]');
  const viewportBase = 'width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content';

  function updateViewport() {
    if (viewport) viewport.setAttribute('content', allowZoom
      ? viewportBase : viewportBase + ', maximum-scale=1, user-scalable=no');
    document.documentElement?.setAttribute?.('data-media-zoom', allowZoom ? 'on' : 'off');
  }
  function updateDimensions() {
    const root = document.documentElement;
    if (!root?.style) return;
    const vv = window.visualViewport;
    const width = Math.round(Math.max(1, Math.min(window.innerWidth || 1, vv?.width || window.innerWidth || 1)));
    const height = Math.round(Math.max(1, Math.min(window.innerHeight || 1, vv?.height || window.innerHeight || 1)));
    root.style.setProperty('--media-viewport-width', width + 'px');
    root.style.setProperty('--media-viewport-height', height + 'px');
  }
  function blocked(event) {
    return !allowZoom && isMobile() && event.cancelable;
  }
  function suppressPinch(event) {
    if (blocked(event) && event.touches?.length > 1) event.preventDefault();
  }
  function suppressGesture(event) {
    if (blocked(event)) event.preventDefault();
  }
  document.addEventListener('touchstart', suppressPinch, {capture:true,passive:false});
  document.addEventListener('touchmove', suppressPinch, {capture:true,passive:false});
  for (const type of ['gesturestart','gesturechange','gestureend']) {
    document.addEventListener(type, suppressGesture, {capture:true,passive:false});
  }
  document.addEventListener('dblclick', suppressGesture, {capture:true,passive:false});
  document.addEventListener('wheel', event => {
    if (blocked(event) && event.ctrlKey) event.preventDefault();
  }, {capture:true,passive:false});

  window.SterlingMediaZoom = Object.freeze({
    setAllowed(value) { allowZoom = value === true; updateViewport(); updateDimensions(); },
    getAllowed() { return allowZoom; }
  });
  window.addEventListener?.('resize',updateDimensions,{passive:true});
  window.addEventListener?.('orientationchange',updateDimensions,{passive:true});
  window.visualViewport?.addEventListener?.('resize',updateDimensions,{passive:true});
  updateViewport();
  updateDimensions();
})();
