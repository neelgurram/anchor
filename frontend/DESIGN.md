# Anchor front end: design system

The brain view is the product. Everything else is quieter, collapsible, or floats on top of it.
Visual layer only: every number on screen is the backend's value, formatted exactly as before.

## Tokens (`src/styles.css` `:root`, mirrored for the 3-D scene in `src/theme.ts`)

| Token | Value | Use |
|---|---|---|
| `--bg` | `#08090b` | page |
| `--surface` / `--surface-2` / `--surface-3` | `#0d0f12` / `#121519` / `#191c21` | rail / open step + cards / inputs |
| `--hair` / `--hair-2` | white 7% / 12% | 1 px borders, dividers |
| `--text` / `--text-2` / `--text-3` | `#eceef1` / 64% / 42% | primary / secondary / tertiary. Never more than these three. |
| `--accent` (`-hi`, `-lo`, `--on-accent`) | `#45d6c4` | the one accent (see rules) |
| `--good` / `--warn` / `--bad` | `#52d39b` / `#f0b45c` / `#ef6b73` | status only, never decoration |
| `--r-control` / `--r-inner` / `--r-panel` / `--r-card` | 10 / 12 / 16 / 24 px | buttons + inputs / nested boxes / steps, HUDs, cards / reserved |
| `--shadow-float` | wide, low-opacity | floating glass only |
| `--glass` + `--glass-blur` | 62% `#0f1115`, blur 20 px | floating overlays on the 3-D view only |
| `--font` / `--font-display` / `--mono` | Inter, then Segoe UI Variable, system | body / big numbers / keycaps, bitstrings |

Data colours (`COLORS` in `theme.ts`): MRI landmark violet, ultrasound candidate sky, trusted green,
rejected red, hidden check point white, suspect ring amber. The error/confidence colormap
(`ERROR_STOPS`) is a data encoding shared with the legend and must not be restyled.

## Rules

1. **One hero surface.** The 3-D brain fills the viewport on a soft studio backdrop (`.stage`;
   the WebGL canvas is transparent). The old full-width metric footer is gone; its six values live
   in one floating readout with a single hero number (navigation map error).
2. **Value hierarchy.** Three text tones. Headings 500 weight with tight tracking. Big numbers use
   `--font-display`, tabular numerals, 40 px in the readout and 26 px in step results.
3. **One accent, spent once per screen.** It marks only (a) the button for the next step of the
   procedure and (b) live solver state (running spinner, replay pulse). Tabs, selected solver,
   segmented controls, step numbers and the craniotomy ring are neutral. The Solver lab uses it for
   its single action ("Show circuit").
4. **Tactile primary.** `.btn.primary`: two radial gradients, inner top highlight, coloured glow,
   sinks 1 px when pressed. Everything else is `.btn.ghost`.
5. **Glass only for floating tools.** `.glass` is used on the readout, legend, view controls and
   banners over the 3-D view. The rail, cards and Results pages are solid.
6. **Live, not decorative.** Motion only for real state: solver running, sampled-answer replay,
   the brain morph and the suspect ring. `prefers-reduced-motion` turns transitions and loops off.
7. **Keyboard-first.** `1` `2` `3` switch views; `Enter` runs the highlighted next step (ignored
   while typing in a field or when a button has focus). Shortcuts are shown as `.kbd` keycaps.
8. **Soft geometry.** Radii 10/12/16, 1 px hairlines, 8 px spacing grid.
9. **Inline chips.** Results read as `.chip`s with status tone: "6 matches trusted",
   "100% actually correct", "off by 19.6 mm", headline chips on Results.
10. **Readable over 3-D.** Any text on the canvas sits on glass (62% fill + blur), never bare.

## Layout

- Header: brand mark (inline SVG), segmented view tabs with keycaps.
- Viewport overlays: readout (top left), banners (top right, stack: alarm, replay, error),
  legend + display caveat (bottom left), colour/movement controls + heat scale (bottom right,
  after correction).
- Rail: "Procedure" progress, five steps. Finished steps 1–3 collapse to a title + result chip
  and re-open on click; steps 4–5 stay open once reached; the comparison table follows.
- Solver lab and Results widen the rail exactly as before.

Icons are hand-drawn inline SVG in `src/icons.tsx` (no emoji, no icon font).
