import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Console } from '../console/Console';
import { decision, json } from './fixtures';

const rows = [
  decision({ session_id: 'SA', action: 'allow', user_id: 'U0001' }),
  decision({ session_id: 'SB', action: 'block', class: 'llm_agent', user_id: 'U0002', trust: 9, fraud_p: 0.9, amount: 49000,
    mandate: { status: 'breach', max_amount: 5000, payee_listed: false, violations: [{ code: 'cap', text: 'Over the spending cap', weight: 1 }], would_pass: ['Pay at most Rs 5,000'] },
    would_pass: ['Pay a listed payee'] }),
];

function stream(...frames: string[]) {
  const enc = new TextEncoder();
  return new Response(new ReadableStream({ start(c) { frames.forEach((f) => c.enqueue(enc.encode(f))); } }), { status: 200 });
}

beforeEach(() => {
  window.history.replaceState(null, '', '/console');
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.startsWith('/api/decisions')) return json({ items: rows, next_cursor: null });
    if (url === '/api/stream') return stream('event: decision\ndata: ' + JSON.stringify(decision({ session_id: 'SC', user_id: 'U0003', action: 'hold', class: 'llm_agent' })) + '\n\n');
    return json({}, 404);
  }));
});
afterEach(() => vi.unstubAllGlobals());

describe('console', () => {
  it('lists decisions from the API and the stream, and filters them', async () => {
    render(<Console />);
    expect(await screen.findByText('U0003')).toBeTruthy();
    expect(screen.getByText('U0001')).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText('Action'), 'block');
    expect(screen.queryByText('U0001')).toBeNull();
    expect(screen.getByText('U0002')).toBeTruthy();
  });

  it('opens the detail drawer with mandate check, ranked reasons and the cost table', async () => {
    render(<Console />);
    await screen.findByText('U0002');
    await userEvent.click(screen.getByRole('button', { name: /Open detail for U0002/ }));
    const dlg = screen.getByRole('dialog');
    expect(within(dlg).getByText('The payments go outside the mandate.')).toBeTruthy();
    expect(within(dlg).getByText('Over the spending cap')).toBeTruthy();
    expect(within(dlg).getByText('Pay a listed payee')).toBeTruthy();
    const items = within(dlg).getAllByRole('listitem').map((li) => li.textContent);
    expect(items.findIndex((t) => t?.includes('Payee is saved'))).toBeLessThan(items.findIndex((t) => t?.includes('Typing and pointer')));
    expect(within(dlg).getByText('Cost of each action on this payment')).toBeTruthy();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('places lanes by declared scenario only and marks wrong calls', async () => {
    const live = [
      decision({ session_id: 'L1', user_id: 'U0101', scenario: 'honest_agent', class: 'llm_agent', action: 'hold' }),
      decision({ session_id: 'L2', user_id: 'U0102', scenario: 'hijacked_agent', class: 'llm_agent', action: 'allow' }),
      decision({ session_id: 'L3', user_id: 'U0103', scenario: 'hijacked_agent', class: 'llm_agent', action: 'block' }),
      decision({ session_id: 'L4', user_id: 'U0104', scenario: 'honest_agent', class: 'llm_agent', action: 'allow' }),
      decision({ session_id: 'L5', user_id: 'U0105', scenario: 'human', action: 'allow' }),
      decision({ session_id: 'L6', user_id: 'U0106', scenario: null, class: 'llm_agent', action: 'block' }),
    ];
    (fetch as any).mockImplementation(async (url: string) => (url === '/api/stream' ? stream() : json({ items: live, next_cursor: null })));
    window.history.replaceState(null, '', '/console?view=live');
    render(<Console />);
    const honest = await screen.findByRole('region', { name: 'Honest agent' });
    const hijacked = screen.getByRole('region', { name: 'Hijacked agent' });
    const human = screen.getByRole('region', { name: 'Human' });
    expect(within(honest).getAllByRole('button')).toHaveLength(2);
    expect(within(hijacked).getAllByRole('button')).toHaveLength(2);
    expect(within(human).getAllByRole('button')).toHaveLength(1);
    expect(within(honest).getAllByText(/Wrong call: an honest session was stopped/)).toHaveLength(1);
    expect(within(hijacked).getAllByText(/Wrong call: a hijacked session was allowed/)).toHaveLength(1);
    expect(within(human).queryByText(/Wrong call/)).toBeNull();
    expect(screen.getByText(/1 decisions have no scenario/)).toBeTruthy();
    const link = screen.getByRole('link', { name: /Open the phone/ });
    expect(link.getAttribute('href')).toMatch(/^\/phone\?user=U01/);
  });

  it('shows an empty state when there is nothing yet', async () => {
    (fetch as any).mockImplementation(async (url: string) => (url === '/api/stream' ? stream() : json({ items: [], next_cursor: null })));
    render(<Console />);
    expect(await screen.findByText('No decisions yet')).toBeTruthy();
  });
});
