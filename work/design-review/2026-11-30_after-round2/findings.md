# Design review, round 2 (30 Nov 2026)

Checked by the dashboard-tester subagent with Chrome DevTools MCP, graphics card view, window 1036x582.
Follows `../2026-11-30_after/findings.md`. Written to disk by the main session from the tester's report.

Console: no errors or warnings. DevTools issue "No label associated with a form field" x25 (Streamlit widgets).

## 1. Ranking order: fixed
- At $700: the 4 complete-score parts first (RTX 5070, RX 9070 XT, RX 9070, RX 9060 XT 16GB), then the divider
  "partial scores below: not comparable with the parts above", then the * parts. RTX 4070 SUPER * is now below the 5070.
- Table has a "Score type" column (complete / partial *), same order. (`ranking_grouped.png`)
- Toggle off: over-budget bars hatched in both groups, still labelled; caption says "Hatched bars are over your budget." (`ranking_over_budget.png`)
- Still confusing:
  - Legend swatches (Gaming, Work and creative apps, Power efficiency) also look hatched when the toggle is off.
  - On the dark theme the "paler" partial bars look darker (solid dark brown), and hatching on them is faint.
  - Partial bars share the score axis, so a longer partial bar (4070 SUPER * at 101) still invites comparison with the 5070 (100).

## 2. Release years 2016-2019: fixed
- Best-value card (RTX 2060 SUPER, score 33, $399): "the most rendering speed per dollar among the parts in your filters
  (value 46, where the GeForce RTX 5070 reference = 100)". No negative percentage. (`years_2016_2019.png`)
- Blender heading "all 15 graphics cards at $700 or less, none of which has a complete score" agrees with the note
  "None of the parts in your budget has a complete score, so there is no overall pick; the Blender row above compares them instead."
- Counts explained: note says "16 of the 16 parts in your filters (at any price)".
- Minor: "value 46" can still read as weak; the two cards are uneven in height because the value line wraps.

## 3. First screen at default size: fixed
- Cards start about 200px higher; both overall cards fully visible. Only the "Score: 100 = …" line is cut off. (`first_screen.png`)
