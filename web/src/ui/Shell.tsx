import type { ReactNode } from 'react';
import { Link } from '../lib/router';
import './shell.css';

const NAV = [
  { id: 'console', to: '/console', label: 'Console' },
  { id: 'results', to: '/results', label: 'Results' },
  { id: 'volunteer', to: '/volunteer', label: 'Volunteer' },
];

/** The volunteer page has no menu: opening the bank from a menu would start a session that is not recorded. */
export function Shell({ current, children, narrow }: { current: string; children: ReactNode; narrow?: boolean }) {
  const volunteer = current === 'volunteer';
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="shell-bar">
        <Link to={volunteer ? '/volunteer' : '/console'} className="mark" aria-label="Warrant home">
          <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true"><rect width="32" height="32" rx="5" fill="currentColor" /><path d="M8 9h16M8 16h16M8 23h9" stroke="var(--paper)" strokeWidth="2.4" strokeLinecap="round" /><circle cx="23" cy="23" r="3.2" fill="#c8402f" /></svg>
          <span>Warrant</span>
        </Link>
        {!volunteer && <nav aria-label="Main">
          {NAV.map((n) => <Link key={n.id} to={n.to} aria-current={current === n.id ? 'page' : undefined}>{n.label}</Link>)}
          <a href="/bank">Mock bank</a>
        </nav>}
      </header>
      <main id="main" className={narrow ? 'shell-main narrow' : 'shell-main'}>{children}</main>
    </>
  );
}
