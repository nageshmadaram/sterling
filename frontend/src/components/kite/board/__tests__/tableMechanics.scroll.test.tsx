import type React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render } from '@testing-library/react';
import { DraggableColHeader, makeHscrollSync } from '../tableMechanics';

const selector = '.sb-head-row, .sb-row-scroll';
let frames: FrameRequestCallback[];
const addBoard = () => {
  const board = document.createElement('div');
  board.className = 'sterling-signal-board';
  const head = document.createElement('div');
  head.className = 'sb-head-row';
  board.appendChild(head);
  const rows = Array.from({ length: 60 }, () => {
    const row = document.createElement('div');
    row.className = 'sb-row-scroll';
    board.appendChild(row);
    return row;
  });
  document.body.appendChild(board);
  return { board, head, rows };
};

const scroll = (handler: ReturnType<typeof makeHscrollSync>, node: HTMLElement, x: number) => {
  node.scrollLeft = x;
  handler({ currentTarget: node } as React.UIEvent<HTMLDivElement>);
};

beforeEach(() => {
  frames = [];
  vi.stubGlobal('requestAnimationFrame', (fn: FrameRequestCallback) => {
    frames.push(fn);
    return frames.length;
  });
});
afterEach(() => {
  document.body.replaceChildren();
  vi.unstubAllGlobals();
});

describe('signal-board horizontal scrolling', () => {
  it('coalesces a burst of scroll events into one board-local DOM sweep per frame', () => {
    const { board, head, rows } = addBoard();
    const sync = makeHscrollSync(selector);
    const query = vi.spyOn(board, 'querySelectorAll');
    for (let i = 1; i <= 40; i++) scroll(sync, head, i * 3);
    expect(frames).toHaveLength(1);
    expect(query).not.toHaveBeenCalled();
    frames.shift()!(16);
    expect(query).toHaveBeenCalledTimes(1);
    expect(head.scrollLeft).toBe(120);
    expect(rows.every(row => row.scrollLeft === 120)).toBe(true);
  });

  it('ignores programmatically generated scroll feedback instead of fanning it out', () => {
    const { head, rows } = addBoard();
    const sync = makeHscrollSync(selector);
    scroll(sync, head, 50);
    frames.shift()!(16);
    // Browsers raise native scroll events asynchronously after scrollLeft is assigned.
    scroll(sync, rows[0], 50);
    scroll(sync, rows[1], 50);
    expect(frames).toHaveLength(0);
    // A real new user gesture in a previously synchronized row still works.
    scroll(sync, rows[0], 90);
    expect(frames).toHaveLength(1);
    frames.shift()!(32);
    expect(head.scrollLeft).toBe(90);
    expect(rows.every(row => row.scrollLeft === 90)).toBe(true);
  });

  it('does not scroll another mounted strategy board that shares the row classes', () => {
    const first = addBoard();
    const second = addBoard();
    const sync = makeHscrollSync(selector);
    scroll(sync, first.rows[2], 84);
    frames.shift()!(16);
    expect(first.head.scrollLeft).toBe(84);
    expect(first.rows.every(row => row.scrollLeft === 84)).toBe(true);
    expect(second.head.scrollLeft).toBe(0);
    expect(second.rows.every(row => row.scrollLeft === 0)).toBe(true);
  });

  it('does not read or write detached row nodes after an unmount', () => {
    const first = addBoard();
    const sync = makeHscrollSync(selector);
    scroll(sync, first.head, 60);
    first.board.remove();
    expect(() => frames.shift()!(16)).not.toThrow();
    expect(first.rows.every(row => row.scrollLeft === 0)).toBe(true);
  });
});

/**
 * jsdom 24 doesn't guarantee PointerEvent is constructible. Build a bubbling
 * pointer event with explicit pointerType/button so React's pointer handler
 * sees the same fields as desktop and mobile browsers.
 */
function dispatchPointer(target: Element | Document, type: string, pointerType: string) {
  const event = new Event(type, { bubbles: true });
  Object.defineProperties(event, {
    pointerType: { value: pointerType },
    button: { value: 0 },
    clientX: { value: 12 },
    clientY: { value: 12 },
  });
  fireEvent(target, event);
}

describe('draggable signal headers on touch devices', () => {
  it('does not intercept a finger swipe with drag listeners', () => {
    const { container, unmount } = render(
      <DraggableColHeader group="left" colKey="instrument" width={140} reorder={vi.fn()}>
        Instrument
      </DraggableColHeader>,
    );
    const header = container.querySelector('[data-col-key]') as HTMLElement;
    expect(header.style.touchAction).toBe('auto');
    const listener = vi.spyOn(document, 'addEventListener');
    dispatchPointer(header, 'pointerdown', 'touch');
    expect(listener.mock.calls.filter(([name]) => name === 'pointermove')).toHaveLength(0);
    listener.mockRestore();
    unmount();
  });

  it('preserves mouse column reordering listeners and cleans up on pointer cancellation', () => {
    const { container, unmount } = render(
      <DraggableColHeader group="left" colKey="instrument" width={140} reorder={vi.fn()}>
        Instrument
      </DraggableColHeader>,
    );
    const header = container.querySelector('[data-col-key]') as HTMLElement;
    const attached = vi.spyOn(document, 'addEventListener');
    const detached = vi.spyOn(document, 'removeEventListener');
    dispatchPointer(header, 'pointerdown', 'mouse');
    expect(attached.mock.calls.some(([name]) => name === 'pointermove')).toBe(true);
    expect(attached.mock.calls.some(([name]) => name === 'pointercancel')).toBe(true);
    dispatchPointer(document, 'pointercancel', 'mouse');
    expect(detached.mock.calls.some(([name]) => name === 'pointermove')).toBe(true);
    expect(detached.mock.calls.some(([name]) => name === 'pointercancel')).toBe(true);
    attached.mockRestore();
    detached.mockRestore();
    unmount();
  });
});
