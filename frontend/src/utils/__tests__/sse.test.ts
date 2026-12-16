import { describe, expect, it } from 'vitest';
import { ServerSentEventParser } from '../sse';

describe('ServerSentEventParser', () => {
  it('handles chunk boundaries, comments, and multiple events', () => {
    const parser = new ServerSentEventParser();
    expect(parser.push(': keep-alive\n\nid: 4\nevent: frame\ndata: {"pct":')).toEqual([]);
    expect(parser.push('50}\n\nevent: signal\ndata: {"symbol":"NIFTY"}\n\n')).toEqual([
      { type: 'frame', data: '{"pct":50}', id: '4' },
      { type: 'signal', data: '{"symbol":"NIFTY"}', id: '4' },
    ]);
  });

  it('joins multiline data and preserves the last event id', () => {
    const parser = new ServerSentEventParser();
    expect(parser.push('id: 8\r\ndata: first\r\ndata: second\r\n\r\n')).toEqual([
      { type: 'message', data: 'first\nsecond', id: '8' },
    ]);
    expect(parser.push('event: trade\ndata: done\n\n')).toEqual([
      { type: 'trade', data: 'done', id: '8' },
    ]);
  });
});
