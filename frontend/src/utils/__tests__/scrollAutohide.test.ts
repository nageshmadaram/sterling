import {afterEach, expect, it, vi} from 'vitest';
import {installScrollAutohide} from '../scrollAutohide';

afterEach(() => {
  document.body.replaceChildren();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

it('keeps one pending timer per scrolling element and hides each after its own idle period', () => {
  vi.useFakeTimers();
  const now = vi.spyOn(performance, 'now');
  let time = 0;
  now.mockImplementation(() => time);
  const advance = (ms: number) => { time += ms; vi.advanceTimersByTime(ms); };
  const first = document.createElement('div');
  const second = document.createElement('div');
  document.body.append(first, second);
  installScrollAutohide();
  const schedule = vi.spyOn(window, 'setTimeout');
  first.dispatchEvent(new Event('scroll'));
  second.dispatchEvent(new Event('scroll'));
  advance(400);
  for (let i = 0; i < 20; i++) first.dispatchEvent(new Event('scroll'));
  expect(schedule).toHaveBeenCalledTimes(2);
  advance(300);
  expect(first).toHaveClass('is-scrolling');
  expect(second).not.toHaveClass('is-scrolling');
  advance(400);
  expect(first).not.toHaveClass('is-scrolling');
  first.dispatchEvent(new Event('scroll'));
  expect(first).toHaveClass('is-scrolling');
  advance(700);
  expect(first).not.toHaveClass('is-scrolling');
});
