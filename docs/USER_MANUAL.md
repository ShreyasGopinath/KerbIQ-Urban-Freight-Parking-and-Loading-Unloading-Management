# KerbIQ user manual (quick guide)

## What KerbIQ is
Delivery vehicles on **Commercial Street, Shivajinagar (Bengaluru)** often have nowhere to stop.
They **double-park** in the lane (slowing traffic), park on the **footpath**, or **circle** looking
for space. The strip of road edge where vehicles stop is the **kerb**.

KerbIQ is a **digital twin**: a computer model of the street that simulates a full delivery day
(06:00–22:00), about 328 deliveries by five vehicle types. You can test kerb policies on it and
see what changes: loading bays, pricing, enforcement, off-peak incentives and more.

It **compares policies under stated assumptions**; it does not forecast the real street exactly.

## Start and sign in
- Open the app: online, at the address you were given; locally, run `make dev` and open
  http://localhost:3000.
- Sign in with the invited account; the eye icon shows the password you typed.
  - A session lasts 12 hours, or until you close the tab. **Sign out** is at the top right.
  - After 5 wrong passwords, wait a minute.
- **Fastest tour:** select **Demo**, then **Play** (Space pauses, ←/→ change scene, Esc exits).

## The screens

### Replay: watch a simulated day
1. Select **Replay**, then **Load demo bundle**.
2. Press **Play** (or Space). Drag the **Delivery day** strip to jump in time; **− / +** change speed.

What you see:
- **Timeline:** teal bars are trips started; the red band is double-parking; the green band is
  loading-bay use.
- **Map dots:** green = parked in a loading bay; amber = on the footpath; red ring = double-parked.
- **Roads:** coloured by how freely traffic flows.
- **Results panel:** the day's totals: deliveries, % parked legally, double-parking minutes,
  delay, CO₂, fines.
- **Layers panel:** switches layers on and off, and explains every colour.

**Run** in the top bar simulates the chosen scenario (a few seconds).

💡 A **scenario** is one set of kerb rules; **baseline** is today's situation. A **seed** fixes
the randomness, so **one seed = one possible day**. Other screens average 20 days.

### Kerb Inspector: one bay
**Click a bay** on the map, or a **busiest bay** in the Layers panel. It shows:
- stops and revenue per day;
- illegal parking on that street;
- a timeline of each stop;
- the vehicle mix;
- an hour-by-day heatmap.

**What if I convert this bay?** creates a Policy Lab draft (no-stopping, ₹20/h, or loading bay).

### Policy Lab: design a policy
1. **Load** a preset, or start from baseline.
2. Select **Add a policy component** and choose any of:
   - **Static loading zones:** dedicate bays where demand or illegal parking is highest;
   - **Flex zones:** rules that change by time of day;
   - **Reservation:** book a slot in advance;
   - **Dynamic pricing:** price follows occupancy;
   - **Off-peak incentive:** shift deliveries out of busy hours;
   - **Micro-hub:** finish deliveries by cargo bike.
3. Adjust **Enforcement** (patrols, fines) and individual bays.
4. Choose **Seeds**, then **Run scenario**.

### Compare: did it help?
Pick **A (status quo)** and **B (policy)**. You get:
- **two synchronised maps**;
- **Difference cards:** change ± range and a verdict;
- **Cost of inaction:** the rupee cost of keeping A;
- **What each component contributes:** a waterfall chart.

💡 A and B run on the **same 20 days**. If a change is bigger than its **±** (a 95% confidence
interval), it's unlikely to be luck. Otherwise it says *no clear change*. Contributions use
**Shapley values**: every combination of the parts is run, so the parts add up to the total.

### Pareto Explorer: best trade-offs
Shows the results of an **automatic search** (80 policy combinations, ₹20,000/day budget cap).

💡 **Pareto-optimal** means no other policy is better on every goal at once. There is no single
best policy, just a menu of sensible trade-offs (delay, CO₂, double-parking, net benefit,
fairness).

- **Filled dots** are optimal. **Drag on the chart or along the axes** to filter.
- Click a policy, then **Replay this policy** or **Open in Policy Lab**.

### Impact Report: one-page summary
For decision-makers. It shows:
- net city benefit (₹/day), vehicle-hours saved, CO₂e, equity, double-parking and legal parking,
  each with its ± range;
- programme costs;
- scenario details (seeds, hashes);
- limitations and assumptions.

**Download PDF** opens your browser's print dialog; choose **Save as PDF**.

💡 **Net city benefit** = revenue + fines − programme cost − value of drivers' lost time. The
programme costs are placeholders for now, so treat this figure with care.

### Copilot: ask in plain English
Select **Copilot** (top bar) and ask, for example, *"How does the combined package compare with
baseline?"* or *"What if we add 30 loading bays where illegal parking is worst?"*
- It shows its steps and may **propose a scenario**: **Run 5 seeds** or **Open in Lab**.
- Answers have **[n] footnotes**; **Sources** shows where each number came from.
- **Every number is checked** against the simulation. Unverifiable wording is replaced by an
  **Automatic summary**.
- It declines questions the model can't answer (weather, accidents, other areas) and values
  outside tested limits.
- **Recorded answers only (not live)** means no AI model is available; replays are labelled.

### About and settings
- **About:** data credits (© OpenStreetMap contributors) and software licences.
- **Layers panel → Colour-blind-safe colours** and **Low-power mode**.
- **Keyboard:** Tab moves through controls, Esc closes panels.

## Try this (about 30 minutes)
1. **Replay** the baseline. When is double-parking worst?
2. **Inspect** the busiest bay. Which hours are busy every day?
3. Make that bay no-stopping, **run** it with 5 seeds and **compare** it with the baseline.
4. Build a package (loading zones + enforcement) and compare. What improved, and what got worse?
5. On **Pareto**, filter to cheap policies with low double-parking, and replay one.
6. Open the **Impact Report** and save it as a PDF.
7. Ask the **Copilot** to explain the trade-offs, then ask *"what if it rains?"* and see how it
   responds.

## Read the numbers honestly
- **Rank policies; don't forecast.** Use the 20-day comparisons for conclusions; a single Replay
  day only shows how things happen.
- **Calibration:** the model is calibrated to published figures, not yet to local field counts.
- **Kerb layout:** generated, not surveyed.
- **Light demand:** demand is light, so pricing policies show little effect.
- **Not modelled:** pedestrians, weather and events.
- Full list: [LIMITATIONS.md](LIMITATIONS.md).

## Troubleshooting
- **"Can't reach the server":** the API isn't running, or is still waking up. Wait and reload;
  locally, run `make dev`.
- **Sent back to Sign in:** your session ended; sign in again.
- **Grey map with no street names:** you're offline, so the offline study-area map is in use.
- **Copilot shows "Recorded answers only":** no AI model is configured; everything else works.

## Glossary
- **Bay:** a 6 m kerb segment.
- **Dwell:** how long a vehicle stays stopped.
- **Compliance:** the share of deliveries parked legally.
- **Vehicle-hours lost:** total extra travel time.
- **Gini:** dwell inequality (0 = equal).
- **Blockage factor:** the share of a lane's capacity a double-parked vehicle removes.
- **p-value:** a small value means the difference is convincing.
- **NSGA-II:** the search algorithm behind the Pareto results.

More: [README](../README.md) · [Model](MODEL.md) · [Validation](VALIDATION.md)
