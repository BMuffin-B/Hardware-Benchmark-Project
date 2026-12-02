# Decisions

My main choices while building this, why I made them, and where the proof is. Dates are when I made them.

## 1. Data: demo values approximated from public sources, not scraped

- **Options I had:** scrape a benchmark site, use one open dataset, type in rounded versions of figures that are widely
  published, or just use random data.
- **What I picked:** rounded approximations of widely reported figures. `tools/make_demo_data.py` writes them into the raw
  files, and every row is labelled as demo.
- **Why:** my proposal already ruled out scraping without permission. One open dataset (like Blender Open Data) only covers one
  test. Random data would make the rankings useless to an actual buyer. Approximations keep the order of the parts realistic
  and I'm upfront that they're not real results.
- **Proof:** the `data_origin` column on every row, and the dashboard header says the figures are demo values.

## 1b. Real data: Blender Open Data only, median of runs, real beats demo

- **Options I had:** scrape review or benchmark sites (PassMark, UserBenchmark, 3DMark, Geekbench Browser), use an open
  dataset, or stay all-demo.
- **What I picked:** the Blender Open Data snapshot from 30 Nov 2026 (CC0 licence), Blender 4.5.x only, single-device runs,
  and the median for each part.
- **Why:** it's the one big source where the licence clearly lets me reuse the data, and it covers all 17 released parts,
  Mac chips included. Sticking to one Blender version keeps the scores comparable. I used the median because it isn't thrown
  off by weird submissions. For example, Apple M5 runs go from 67 to 285 samples/min, and the median is 275.
- **Real beats demo:** if there's open data for a part and test, I set the demo values for that test aside instead of
  averaging them in (`rules.origin_priority`). Otherwise 12 demo samples would blur 1,556 real runs a little, and nobody
  reading the dashboard could tell which one they were looking at.
- **Limits:** these are volunteers' machines, so cooling and power settings are unknown. The RX 9060 XT 8 GB and 16 GB
  aren't separated, the M4 Max 14- and 16-core CPUs aren't separated, and the M5 Max only has 8 runs.
- **Proof:** `data/sources/blender-opendata/<snapshot>/manifest.json` and `runs_extract.csv` (9,390 runs).

## 1c. Older GeForce cards and budget CPUs: Blender only, compared fairly

- **What's included:** GeForce GTX 10/16 and RTX 20/30/40 (33 cards; the 10 series was GTX, RTX started with the 20 series),
  plus 17 desktop CPUs that launched at $300 or less. Only real Blender Open Data results. There are no gaming numbers for
  these because I couldn't find a source I'm allowed to reuse.
- **Intel F/KF chips count with the main chip:** they're the same silicon, just without integrated graphics. Without them,
  several Intel parts were based on 2-3 runs (the i3-12100 has 6 runs alone, 18 with the F). My first Blender batch only
  used exact names.
- **NVIDIA backend:** OptiX for every card, GTX included, so all NVIDIA cards are measured the same way. GTX cards don't have
  ray-tracing cores, so they score really low (GTX 1080 Ti = 13 vs RTX 5070 = 100). That's real, not a mistake.
- **Specs and prices:** cited to Wikipedia's GPU and CPU lists, because most manufacturer pages for old parts are gone. I had
  a script check them against the cited pages, and 7 values got corrected to match the source, e.g. GTX 1070 Ti launch
  price $449 -> $399 and RTX 2080 Ti launch date 27 -> 20 Sept 2018.
- **Partial scores and the headline:** these parts only have a partial overall score (Blender only). In overall mode, the
  "best value" and "fastest" picks now only use parts with complete scores. Before I changed this, the RTX 4070 SUPER showed
  up as the fastest card under $700 just because its score was Blender alone. **Compare by** a single test (e.g. Blender)
  ranks every part on the same measurement.

## 2. Reference parts: RTX 5070 (GPU) and Core Ultra 7 265K (CPU) = 100

- **Options I had:** fastest part = 100, slowest = 100, or a mid-range part = 100.
- **What I picked:** a mid-range current part.
- **Why:** that way 100 means "what a typical buyer gets", and 150 just reads as "half again as fast". The reasons are
  written in `config/scoring.json`.
- **Proof:** the verify check "reference parts score 100" in every `04_verify.json`.

## 3. Cap each test index at 200

- **Options I had:** no cap, cap at 200, log scale, or drop efficiency for Mac chips.
- **What I picked:** cap at 200, but still show the uncapped number.
- **Why:** in my first test run the Apple M5 scored about 420 on efficiency (Cinebench points per watt). That pushed its
  overall score to 217, way above every other CPU, mostly because of that one ratio. A cap is easy to explain and you can
  still see it in the breakdown table.
- **Proof:** before: M5 overall 217.3 in `work/runs/20261130-120014_bench_2026-11-01/summary.md` (a test run I staged
  before adding the cap and never published). After: 138.5 with the same data. See `index_cap_why` in `config/scoring.json`.

## 4. Mac chips: compared as CPUs, no value score

- **Options I had:** a separate "SoC" category, include them as CPUs with whole-system prices, or include them as CPUs
  without a value score.
- **What I picked:** CPU category, partial score (no gaming test), no value index.
- **Why:** they run the same CPU benchmarks, but you can only buy them inside a whole Mac, so comparing a Mac's price to a
  bare CPU's price wouldn't be fair.

## 5. Upcoming parts: projections only, hidden by default

- **What I picked:** catalog status `upcoming`, results only accepted with `data_origin = projected`, never shown as
  "best value", and off by default on the dashboard.
- **Why:** buyers want to know if it's worth waiting, but rumours shouldn't get mixed in with test results. I checked release
  timing on 30 Nov 2026: RTX 50 SUPER reported for early 2027, the Nova Lake-S flagship later in 2027, and Zen 6 desktop
  reported for H2 2027.

## 6. Agents: a reviewer that checks by recalculating, and a person who approves

- **Why a reviewer subagent:** the main session wrote the pipeline, so it shouldn't be the one grading its own figures. The
  reviewer runs `verify.py` (written separately from the scoring code) and hand-checks rows against the raw file.
- **Why a person approves:** it's a course rule, and it's the last line of defence against a bad batch. `publish` won't run
  without `VERDICT: PASS` and a name.
- **Why Chrome DevTools MCP:** after each run it confirms the dashboard actually shows the new data (date check) and saves a
  screenshot.

## 7. Safety on messy and hostile files

- Bad rows get rejected with a reason (blank, negative, out of range, unknown part, future date). If more than 25% are bad,
  the run stops.
- If the file has text that reads like instructions to an agent, the run stops before anything gets cleaned.
- **Proof:** run `data/raw/bench_2026-11-22_broken-test.csv` and keep the log.

## 8. Dashboard design fixes after the Chrome DevTools review (30 Nov 2026)

After the legacy/budget run, the dashboard-tester (Chrome DevTools MCP) went through the page and listed problems a
first-time builder would run into. I picked three and fixed them. Before/after screenshots are in
`work/runs/20261130-140913_bench_blender-opendata-legacy-budget_2026-11-30/` (before) and `work/design-review/2026-11-30_after/` (after).

1. **Headline got cut off** ("GeForce RT…"): the picks used `st.metric`, which truncates. I switched to bordered cards where
   the names wrap.
2. **The 50 older/budget parts could never be picked** in the default view, because their overall score is Blender-only so
   they're left out of the overall picks. I added a second headline row, "On Blender rendering only", which compares every
   part in budget on the one test they all have, and rewrote the warning to explain why parts are marked *.
3. **Ranking ignored the budget** (it listed the RTX 5090 under "$700 or less"). I added an "Only parts at $X or less"
   toggle, on by default. Parts with no comparable price (Mac chips, upcoming) stay in and are labelled.

**Round 2** (from the tester's after-check, `work/design-review/2026-11-30_after/findings.md`):

4. **Ranking order:** Blender-only parts (partial score) were ranked above complete-score parts (RTX 4070 SUPER * above RTX
   5070). That's the same unfair comparison I'd already fixed in the headline. Now complete-score parts come first, and
   partial-score parts come after a divider, with paler bars and a "Score type" column in the table. Over-budget bars are
   hatched instead of just labelled.
5. **Negative "best value"** ("-54% … vs the RTX 5070" in a view that didn't even include the 5070): now it says it's the
   most per dollar among the parts in your filters, and gives the value number against the reference.
6. **Counts and wording:** the note now says "parts in your filters (at any price)" so it matches the Blender row, and it
   only mentions "the overall picks" or "the Blender row" when they're actually on screen.
7. **Cards too low on the first screen:** I moved the "where the figures come from" line below the picks so the cards sit
   higher.
8. Found while testing: the scoring tab printed "Value = Value = …". Fixed.

**Round 3** (1 Dec 2026, from `work/design-review/2026-11-30_after-round2/findings.md`; after-check in `work/design-review/2026-12-01_round3/`):

9. **Legend looked hatched** when over-budget bars were showing. The legend uses plain swatches now.
10. **"Paler" partial bars actually looked darker** on the dark theme (transparency over a dark background). Now they're a
    lighter tint of the same colour.
11. **Partial bars still made people compare them** by length. Partial-score parts now get their own chart under the main
    ranking, with a heading saying they can't be compared. Both use the same x scale, so nothing gets stretched.

## 9. Show rank and range, so a score can be read without knowing the scale (1 Dec 2026)

- **Problem:** "Score 100" or "value 46" doesn't mean anything to a first-time builder unless they know what counts as low
  or high.
- **Inspiration:** UserBenchmark shows a speed rank ("10th / 453"), a spread of user runs (poor / great bench) and scores per
  task.
- **What I picked:** a "Ranks 4th of 8 · range: low 61, average 114, high 175" line on the headline cards, a rank column in
  the table, and a section for any part that shows its rank and which third it's in, a strip of all parts with low / average
  / high, a tile per kind of task, and a histogram of its real Blender Open Data runs marked with poor (10th percentile),
  typical (median) and great (90th percentile).
- **Fairness:** the field is every *released* part in the database at any price (not just in budget), and in overall mode
  only parts with a complete score. A partial-score part gets ranked on Blender instead. Upcoming parts are never ranked.
- **Why the run spread reads `data/sources/`:** the per-run extract is the cited source behind the medians, and the dashboard
  only reads it. It shows whether a median is solid (RTX 5070: 914 runs, 93 / 100 / 106) or thin (M5 Max: 8 runs).
- **How it's different from UserBenchmark:** I don't blend the tests into one hidden "effective speed". The weights stay
  visible and you can change them.

## 10. Comparison gets its own tab at the top (1 Dec 2026)

- **Problem:** "Compare parts side by side" was a tab at the bottom of a long page, so most people would never find it, and
  it was just two tables.
- **What I picked:** four tabs right under the title and data date: *Best value for your budget* (opens first, so the key
  figure is still the first thing you see), *Compare … head to head*, *How the score is worked out*, and *Where the data
  comes from*. The "What this data cannot tell you" line stays below all the tabs.
- **What the comparison shows** for 2 to 4 parts (any part, ignoring the sidebar filters, but using the sidebar weights):
  cards with score, rank, price, value and green "best at" badges; a grouped bar chart for every test (reference = 100);
  a "how much faster or slower" table against a part you choose; box plots of real Blender runs; spec differences written
  out; and all the raw results.
- **Fairness:** parts with a partial score and upcoming parts never get a badge, and the overall score and value say
  "not comparable" if either side is partial. Colours follow the order you picked the parts, not the brand, so two NVIDIA
  cards still look different.
- **Proof:** screenshots in `work/design-review/2026-12-01_compare-tab/`.

Still not done (smaller stuff): some chart labels overlap, there are leftover columns in the Blender-only table, there's no
note on the page about the 200 cap, and no note explaining why GTX cards score so low in Blender.

## 11. Where I caught the agent's mistake, and outside feedback

- One feedback I received from a friend who is also familiar with building PCs was that one of the main features of the site is to compare different hardware with each other. However, how Claude initially laid it out, the comparison was at the very bottom of the home page, making it inconvenient to constantly scroll down to compare items and use the main point of the site. I corrected this by adding it to the top as a secondary tab, as well as other useful tabs with information such as ranking process and sources. (12/1/26)

## 12. No personal names in anything I upload (2 Dec 2026)

- **Problem:** the publish step records the approver's name, so my name was in the run logs, every `05_publish.json`,
  the database, and the "Approved by" column on the dashboard. The cloud app and the GitHub repo are public, and the
  course takes 10 points off for personal data in the project.
- **Options I had:** keep my name (it shows a real person approved), leave `work/runs/` out of the upload, or replace the
  name with a role.
- **What I picked:** before uploading, every approver name becomes "Team Member": in the run logs, `05_publish.json`, the
  local database and the cloud database. Each run log has a `privacy` line saying when and why the name was changed, so
  the logs stay honest. The cloud copy (`tools/copy_to_cloud.py` and `publish`) always writes "Team Member".
- **Why:** the approval step still means the same thing (a person said yes before anything was published); only who it
  was is hidden. Leaving out `work/runs/` would lose the run logs the course asks for.
- **Also checked:** no emails, surnames or usernames in any other file. The slide deck's screenshots had my Windows
  username in their hidden alt-text, so I replaced it with a description. `.env` and `.streamlit/secrets.toml` hold the
  database login and are never committed.
- **Going forward:** approve new runs as "Team Member", and search the project for names again right before uploading.
