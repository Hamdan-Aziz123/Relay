# Dark mode

The sun / moon button in the top bar (and on the sign-in pages) switches light ↔ dark with one
click. The icon shows where a click takes you: a moon in light mode, a sun in dark mode.
Until the first click the theme follows the computer's setting ("system"). The choice is saved
in this browser (`localStorage`, key `relay-theme`).

How it works
- Every colour is a CSS variable (design token) in `frontend/src/app/globals.css`.
  The `.dark` block gives each token a dark value, so every page switches at once.
- `frontend/src/lib/theme-script.ts` runs in `<head>` before the page is painted (no white flash).
  `frontend/src/lib/theme.tsx` keeps the choice and follows system changes and other tabs.
- Filled buttons, the active sidebar item and counters use `*-fill` tokens
  (`bg-primary-fill`, `bg-ai-fill`, `bg-danger-fill`) that stay the same in both modes, so white
  text on them keeps its contrast. `text-primary`, `text-danger` … get lighter in dark mode.
- Contrast in dark mode (WCAG AA needs 4.5:1): body text 14:1, secondary 8.7:1, muted 6:1,
  links 6.8:1, badges 7.5–11:1.

Rules for new screens
- Use tokens only (`bg-surface`, `text-ink-muted`, `border-border` …). No hex colours and no
  `bg-white` / `text-gray-*` in components.
- White text only on a `*-fill` colour or the navy sidebar.
- `make e2e` runs the axe accessibility check on every main page in light AND dark mode.
