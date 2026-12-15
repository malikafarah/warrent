import type { ReactElement } from 'react';
import { actionLabel } from '../lib/format';
import type { Action } from '../lib/types';

// The shape differs per action so the stamp does not rely on colour alone.
const SHAPE: Record<Action, ReactElement> = {
  allow: <circle cx="5" cy="5" r="4" fill="currentColor" />,
  step_up: <path d="M5 1 9 9H1z" fill="currentColor" />,
  hold: <rect x="1" y="1" width="8" height="8" fill="currentColor" />,
  block: <path d="M3 0h4l3 3v4l-3 3H3L0 7V3z" fill="currentColor" />,
};

export function Stamp({ action }: { action: Action }) {
  return (
    <span className={`stamp ${action}`}>
      <svg viewBox="0 0 10 10" aria-hidden="true">{SHAPE[action]}</svg>
      {actionLabel(action)}
    </span>
  );
}
