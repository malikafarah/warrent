import { describe, expect, it } from 'vitest';
import { parseFrames } from '../lib/sse';

describe('parseFrames', () => {
  it('reads complete frames and keeps the unfinished rest', () => {
    const out = parseFrames('event: decision\ndata: {"a":1}\n\n: ping\n\nevent: decision\ndata: {"b"');
    expect(out.frames).toEqual([{ event: 'decision', data: '{"a":1}' }]);
    expect(out.rest).toBe('event: decision\ndata: {"b"');
  });
  it('joins multi-line data and defaults the event name', () => {
    expect(parseFrames('data: a\ndata: b\n\n').frames).toEqual([{ event: 'message', data: 'a\nb' }]);
  });
  it('handles CRLF', () => {
    expect(parseFrames('event: x\r\ndata: 1\r\n\r\n').frames).toEqual([{ event: 'x', data: '1' }]);
  });
});
