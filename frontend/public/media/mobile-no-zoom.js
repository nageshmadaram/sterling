/* Isolated Space/Echo viewport policy. User zoom preference is kept in
 * each owner's TV/Radio extras, not shared with KITE or the parent app. */
(() => {
  'use strict';
  let allowZoom = false;
  const isMobile = () => typeof window.matchMedia === 'function'
    && window.matchMedia('(max-width: 1023px)').matches;
  const viewport = document.querySelector?.('meta[name="viewport"]');
  // iPadOS desktop-mode Safari advertises MacIntel with multiple touch points.
  const ios = /iPhone|iPad|iPod/i.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  document.documentElement?.toggleAttribute?.('data-media-ios', ios);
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
    const layoutWidth = Math.max(1, window.innerWidth || root.clientWidth || 1);
    const layoutHeight = Math.max(1, window.innerHeight || root.clientHeight || 1);
    // iOS WebKit can report zero/tiny visualViewport dimensions during the
    // native video transition. Reject these transient samples: a 1px CSS
    // viewport collapses every fixed sheet and makes controls unreachable.
    const visibleWidth = vv?.width > 200 ? vv.width : layoutWidth;
    const visibleHeight = vv?.height > 200 ? vv.height : layoutHeight;
    const width = Math.round(Math.min(layoutWidth, visibleWidth));
    const height = Math.round(Math.min(layoutHeight, visibleHeight));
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
  window.visualViewport?.addEventListener?.('scroll',updateDimensions,{passive:true});
  window.addEventListener?.('pageshow',updateDimensions,{passive:true});
  updateViewport();
  updateDimensions();
})();
