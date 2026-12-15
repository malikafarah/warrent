# Notice

Warrant web includes code taken from Paylock (apps/web, Apache-2.0, copyright its authors). Paylock was only read, never changed.

Copied or adapted:

- `src/lib/useModal.ts`: copied from `apps/web/src/components/useModal.ts`; the tooltip gate was removed. Focus trap, Escape, scroll lock and focus return for the drawer.
- `src/lib/util.ts`: `cx`, `FOCUSABLE` and `focusables` from `apps/web/src/components/util.ts`.
- `src/lib/sse.ts`: the fetch-based event stream with a stall watchdog and jittered backoff follows `apps/web/src/lib/events.tsx`. Rewritten for Warrant's single `decision` event.

Fonts (bundled in `src/styles/fonts`, SIL Open Font License 1.1): Newsreader, Public Sans, IBM Plex Mono.
