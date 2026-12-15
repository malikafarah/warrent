import { useId, useRef, type ReactNode } from 'react';
import { useModal } from '../lib/useModal';

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  const panel = useRef<HTMLDivElement>(null);
  const id = useId();
  useModal(open, panel, onClose);
  if (!open) return null;
  return (
    <div className="drawer-wrap">
      <div className="drawer-scrim" onClick={onClose} aria-hidden="true" />
      <div ref={panel} className="drawer" role="dialog" aria-modal="true" aria-labelledby={id} data-modal tabIndex={-1}>
        <header className="drawer-head">
          <h2 id={id}>{title}</h2>
          <button type="button" className="btn" data-close onClick={onClose}>Close</button>
        </header>
        <div className="drawer-body">{children}</div>
      </div>
    </div>
  );
}
