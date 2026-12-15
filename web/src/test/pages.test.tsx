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

  it('groups real before simulated, with interval, n and proper formats', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json({
      generated_at: '2026-12-15T08:00:00Z', dataset: {},
      metrics: [
        { id: 'fraud.roc_auc.simulated', name: 'Fraud ROC-AUC', value: 1, test_set: 'simulated: test split: n=40, 4 groups', baseline: 0.5, baseline_name: 'strong simple rule', status: 'measured', origin: 'simulated', n: 40, ci95: [0.97, 1] },
        { id: 'cost.per_1000.real', name: 'Cost per 1,000 sessions (Rs)', value: 44123.4, test_set: 'real: test split: n=30, 6 groups', baseline: 61000, status: 'measured', origin: 'real', n: 30, ci95: [40000, 48000] },
        { id: 'friction.honest_agent.allow.real', name: 'Share of honest agents: allow', value: 0.875, test_set: 'real: x', baseline: 0, status: 'measured', origin: 'real', n: 8, ci95: null },
        { id: 'fraud.roc_auc.real', name: 'Fraud ROC-AUC', value: null, test_set: 'real: test split: n=12, one class only', baseline: null, status: 'not attempted', origin: 'real', n: 12 },
        { id: 'actor.macro_f1.real', name: 'Actor macro-F1', value: null, test_set: 'real: no sessions', baseline: null, status: 'not attempted', origin: 'real', n: 0 },
      ],
    })));
    render(<Results />);
    const heads = (await screen.findAllByRole('heading', { level: 2 })).map((h) => h.textContent);
    expect(heads.indexOf('Real sessions')).toBeLessThan(heads.indexOf('Simulated sessions'));
    expect(screen.getByText('Rs 44,123')).toBeTruthy();
    expect(screen.getByText(/Rs 40,000 to Rs 48,000/)).toBeTruthy();
    expect(screen.getByText('87.5%')).toBeTruthy();
    expect(screen.getByText('1.000')).toBeTruthy();
    expect(screen.getByText(/0.970 to 1.000/)).toBeTruthy();
    expect(screen.getByText(/Only one class in this slice \(n = 12\)/)).toBeTruthy();
    expect(screen.getByText(/No sessions in this slice/)).toBeTruthy();
    expect(screen.getByText('40')).toBeTruthy();
  });
});

describe('volunteer', () => {
  beforeEach(() => { localStorage.clear(); });

  it('needs explicit consent, then keeps a pseudonymous id and shows progress out of 25', async () => {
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
    expect(screen.getByText('0 of 25 done')).toBeTruthy();
    const link = screen.getByRole('link', { name: /Open the practice bank/ });
    expect(link.getAttribute('href')).toBe(`/bank?volunteer=${stored.pid}`);
  });

  it('withdraws by clearing the id', async () => {
    localStorage.setItem('warrant.volunteer', JSON.stringify({ pid: 'V-ABCDE', consent: true, assistive: false, sessions: ['a', 'b'] }));
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    render(<Volunteer />);
    expect(screen.getByText('2 of 25 done')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: /Clear my id/ }));
    expect(localStorage.getItem('warrant.volunteer')).toBeNull();
    expect(screen.getByRole('heading', { name: /Help test a bank fraud check/ })).toBeTruthy();
  });
});
