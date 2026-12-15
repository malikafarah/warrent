// Adapted from Paylock apps/web/src/components/util.ts (Apache-2.0): cx, FOCUSABLE, focusables.
export const cx = (...c: (string | false | null | undefined)[]): string => c.filter(Boolean).join(' ');

export const FOCUSABLE = 'a[href],area[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),iframe,[tabindex]:not([tabindex="-1"]),[contenteditable=true]';

export function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => !el.hasAttribute('inert') && el.getAttribute('aria-hidden') !== 'true');
}
