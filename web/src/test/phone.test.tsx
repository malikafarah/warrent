import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Phone } from '../phone/Phone';
import { json } from './fixtures';

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

describe('phone', () => {
  it('polls every 2 seconds and shows new messages', async () => {
    window.history.replaceState(null, '', '/phone?user=U0001');
    let messages: unknown[] = [];
    const f = vi.fn(async () => json({ messages }));
    vi.stubGlobal('fetch', f);
    render(<Phone />);
    expect(await screen.findByText(/No messages yet/)).toBeTruthy();
    expect(f).toHaveBeenCalledWith('/api/phone/U0001', undefined);
    messages = [{ session_id: 'S1', code: '482913', payee: 'City Power', amount: 22000, created_at: '2026-12-15T08:30:00Z' }];
    await act(async () => { await vi.advanceTimersByTimeAsync(2100); });
    expect(await screen.findByText('482913')).toBeTruthy();
    expect(f.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it('asks for a customer id when none is given', () => {
    window.history.replaceState(null, '', '/phone');
    render(<Phone />);
    expect(screen.getByLabelText('Customer id')).toBeTruthy();
  });
});
