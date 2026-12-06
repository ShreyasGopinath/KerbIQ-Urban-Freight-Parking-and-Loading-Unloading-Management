# /ui-review

After any UI or frontend change:

1. Ensure the Next.js dev server is running (`make dev`).
2. Take Playwright screenshots at two viewports:
   - Desktop: 1440 × 900
   - Mobile: 390 × 844 (iPhone 14 equivalent)
3. Review each screenshot for:
   - Layout integrity (no overflow, no broken grid)
   - Colour contrast (WCAG AA — accent cyan/teal, amber, red, green on dark background)
   - Loading, empty, and error states are present
   - Charts have titles, units, and tooltips
4. Report pass/fail per viewport with observations.
5. Fix any issues before declaring the task done.
