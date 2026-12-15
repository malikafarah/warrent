import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Results } from '../results/Results';
import { Volunteer } from '../volunteer/Volunteer';
import { json } from './fixtures';

afterEach(() => vi.unstubAllGlobals());

describe('results', () => {
  it('shows an empty state before the results exist', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json({ detail: 'none' }, 404)));
    render(<Results />);
    expect(await screen.findByText('No results yet')).toBeTruthy();
  });

  it('shows one row per metric, with not attempted where it applies', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json({
      generated_at: '2026-12-15T08:00:00Z', dataset: { origin: { volunteer: 3, simulated: 100 } },
      metrics: [
        { id: 'auc', name: 'Fraud AUC', value: 0.91, test_set: 'heldout', baseline: 0.7, status: 'measured' },
        { id: 'real', name: 'Real human recall', value: null, test_set: null, baseline: null, status: 'not attempted' },
      ],
    })));
    render(<Results />);
    const t = await screen.findByRole('table');
    const rows = within(t).getAllByRole('row');
    expect(rows).toHaveLength(3);
    expect(within(rows[1]!).getByText('0.91')).toBeTruthy();
    expect(within(rows[1]!).getByText('heldout')).toBeTruthy();
    expect(within(rows[2]!).getByText('Not attempted')).toBeTruthy();
  });
});

describe('volunteer', () => {
  beforeEach(() => { localStorage.clear(); });

  it('needs explicit consent, then keeps a pseudonymous id and shows progress out of 9', async () => {
    render(<Volunteer />);
    const u = userEvent.setup();
    await u.click(screen.getByRole('button', { name: /Start the first session/ }));
    expect(screen.getByRole('alert').textContent).toMatch(/Tick the first box/);
    expect(localStorage.getItem('warrant.volunteer')).toBeNull();
    await u.click(screen.getByLabelText(/I have read this page/));
    await u.click(screen.getByLabelText(/assistive technology/));
    await u.click(screen.getByRole('button', { name: /Start the first session/ }));
    const stored = JSON.parse(localStorage.getItem('warrant.volunteer')!);
    expect(stored).toMatchObject({ consent: true, assistive: true, sessions: [] });
    expect(stored.pid).toMatch(/^V-[A-Z0-9]{5}$/);
    expect(screen.getByText('0 of 9 done')).toBeTruthy();
    const link = screen.getByRole('link', { name: /Open the practice bank/ });
    expect(link.getAttribute('href')).toBe(`/bank?volunteer=${stored.pid}`);
  });

  it('withdraws by clearing the id', async () => {
    localStorage.setItem('warrant.volunteer', JSON.stringify({ pid: 'V-ABCDE', consent: true, assistive: false, sessions: ['a', 'b'] }));
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    render(<Volunteer />);
    expect(screen.getByText('2 of 9 done')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: /Clear my id/ }));
    expect(localStorage.getItem('warrant.volunteer')).toBeNull();
    expect(screen.getByRole('heading', { name: /Help test a bank fraud check/ })).toBeTruthy();
  });
});
