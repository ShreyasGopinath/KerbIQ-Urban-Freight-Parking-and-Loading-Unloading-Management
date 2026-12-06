# KerbIQ user manual

This manual walks you through every screen of KerbIQ. Along the way it explains the ideas behind
the project, so you can use the app, and explain it to others, without any background in traffic
modelling.

> **How to read this manual.** Boxes marked **💡 Concept** explain an idea the first time you meet
> it. Boxes marked **⚠️ Keep in mind** point out where the numbers have limits. If you only have
> 10 minutes, do [Part 2: the guided tour](#part-2-the-10-minute-guided-tour).

**Contents**
1. [What KerbIQ is, and why it exists](#part-1-what-kerbiq-is-and-why-it-exists)
2. [The 10-minute guided tour](#part-2-the-10-minute-guided-tour)
3. [Starting the app and signing in](#part-3-starting-the-app-and-signing-in)
4. [Replay: watching a simulated day](#part-4-replay-watching-a-simulated-day)
5. [Kerb Inspector: one bay up close](#part-5-kerb-inspector-one-bay-up-close)
6. [Policy Lab: designing a policy](#part-6-policy-lab-designing-a-policy)
7. [Compare: did the policy help?](#part-7-compare-did-the-policy-help)
8. [Pareto Explorer: the best trade-offs](#part-8-pareto-explorer-the-best-trade-offs)
9. [Impact Report: the one-page summary](#part-9-impact-report-the-one-page-summary)
10. [Demo Mode: the cinematic tour](#part-10-demo-mode-the-cinematic-tour)
11. [Policy Copilot: asking questions in plain English](#part-11-policy-copilot-asking-questions-in-plain-english)
12. [About, accessibility and settings](#part-12-about-accessibility-and-settings)
13. [Exercises: explore the whole app](#part-13-exercises-explore-the-whole-app)
14. [How to read the numbers honestly](#part-14-how-to-read-the-numbers-honestly)
15. [Troubleshooting and FAQ](#part-15-troubleshooting-and-faq)
16. [Glossary](#part-16-glossary)

---

## Part 1: What KerbIQ is, and why it exists

### The problem
Walk down **Commercial Street in Shivajinagar, Bengaluru**, and you'll see goods three-wheelers,
small trucks (like the Tata Ace), bigger trucks, handcarts and cargo bikes delivering to shops all
day. Most have nowhere official to stop, so they:
- **double-park:** stop in the traffic lane, blocking part of the road and slowing everyone;
- **park on the footpath:** pushing pedestrians into the road;
- **circle around** looking for a space: wasting time and fuel.

The strip of road edge where vehicles stop is called the **kerb** (American English: *curb*).
Managing the kerb is one of the cheapest ways a city can reduce congestion, but it is hard to know
*which* rule works before trying it on a real street.

### What KerbIQ does
KerbIQ is a **digital twin**: a computer model of the street that behaves like the real one. You
can try policies on it safely and cheaply:
1. It **simulates a full working day** (06:00–22:00) of deliveries: every vehicle drives, looks
   for a place to stop, parks (legally or not), unloads, and leaves.
2. It lets you **apply policies**: dedicated loading bays, time-based rules, booking systems,
   pricing, off-peak delivery incentives, consolidation hubs, enforcement patrols, or changes to
   a single bay.
3. It **measures the results**: double-parking, legal parking, delays, emissions, fairness,
   revenue and cost.
4. It **compares policies fairly**, with statistics that say how sure we can be.
5. It **searches automatically** for good policy combinations.
6. A **Copilot** answers questions in plain English using only numbers the simulation produced.

> **💡 Concept: simulation, not forecast.** KerbIQ tells you how policies compare *in a model of
> the street, under stated assumptions*. It is a laboratory, not a crystal ball. Part 14 explains
> what that means for how you use the numbers.

### What's in the model
- **The street network:** about 1.4 km across, centred on Commercial Street, taken from
  **OpenStreetMap** (556 junctions, 1,425 road segments).
- **The kerb:** 7,612 short kerb segments called **bays**, each about 6 m long. 4,580 are legal
  loading bays; 3,032 are no-stopping kerb.
- **The demand:** about **328 deliveries a day** to 124 shops and businesses, spread over the day
  with realistic peaks.
- **The vehicles:** handcarts, cargo bikes, goods three-wheelers, light trucks (LCV) and medium
  trucks (MCV). Each has its own size, typical stop length and emissions.

---

## Part 2: The 10-minute guided tour
If you're new, this is the fastest way to see everything.

1. **Sign in** (Part 3).
2. Select **Demo** in the top bar, then **Play**. Six short scenes play automatically:
   - the morning peak and its double-parking;
   - what doing nothing costs;
   - applying a policy package;
   - a side-by-side before and after;
   - the automatic search for good policies;
   - a question to the Copilot.

   Press **Space** to pause, the **arrow keys** to move between scenes, and **Esc** to leave.
3. After the tour, select **Replay** and press **Load demo bundle**. You'll see the full map of the
   simulated day. Continue with Part 4.

---

## Part 3: Starting the app and signing in

### Opening KerbIQ
- **Online:** open the website address you were given.
- **On your own computer**, from the project folder (needs the tools in the README):
  - `make dev` starts the app for development. Open **http://localhost:3000**.
  - **or** `docker compose up --build` starts the packaged app. Open **http://localhost:3000**.

### Signing in
KerbIQ has **one invited account**. On the **Sign in** page:
1. Type the **username** and **password** you were given (or created with `scripts/add_user.py`).
2. Press **Sign in** (or Enter). The **eye icon** shows the password you typed, to check for typos.
3. You return to the page you were trying to open.

Good to know:
- A session lasts **12 hours**, or until you **close the browser tab**.
- **Sign out** is at the top right.
- After **5 wrong passwords in a minute**, sign-in pauses for a minute. This protects the account.
- If the page says sign-in is **not enabled**, the server has no account configured (normal when
  developing locally); just select **Open KerbIQ**.

> **💡 Concept: why a login?** The app can run new simulations and ask an AI model questions,
> which uses computing time and the AI provider's quota. The login keeps that for invited people.

### The top bar
Always visible:
- the **section tabs:** Replay · Policy Lab · Compare · Pareto · Report · Demo · About. On phones,
  these are a drop-down menu;
- the **Copilot** button;
- **Sign out**.

On Replay, the top bar also has a **scenario picker**, a **Run** button and a **clock** showing
the simulated time.

---

## Part 4: Replay: watching a simulated day
Replay is the heart of the app: a 3D map of the study area that plays back one simulated day.

### Getting started
1. Select **Replay**.
2. Press **Load demo bundle**. This loads precomputed runs, so you don't have to wait for a
   simulation.
3. The **scenario picker** (top bar) shows which scenario you're watching, e.g. *baseline*.

> **💡 Concept: scenario.** A scenario is one set of rules for the kerb. **Baseline** means
> today's situation: free kerb, light enforcement. Other scenarios add policies. Every scenario
> is a small text file in the `scenarios/` folder.

### Moving around the map
- **Drag** to pan, **scroll** or pinch to zoom.
- **Right-drag**, or **Ctrl + drag**, to tilt and rotate in 3D.
- Under **View** (left panel), the presets **Area**, **Street** and **Kerb** jump to useful camera
  angles.

### The timeline (bottom dock)
The **Delivery day** strip shows the whole day from 06:00 to 22:00:
- **teal bars:** how many trips started in each 5-minute window (the day's rhythm);
- **red band:** double-parking at that time;
- **green band:** loading-bay use at that time.

Controls:
- the **Play / Pause** button, or **Space**;
- **click or drag** on the strip to jump to any time; **← / →** step through time;
- **− / +**, or the **− / +** keys, change the playback speed (e.g. 60× means one real second =
  one simulated minute).

### What you see on the map
The **Layers** panel (left) explains every colour and lets you switch layers on and off:

| Layer | What it shows |
|---|---|
| **Road speed** | Each street coloured by how freely traffic flows (teal = free, amber = slowing, red = heavily slowed). |
| **Kerb bays** | Loading bays (teal when free, taller and brighter when in use) and no-stopping kerb (grey). Also lists the **busiest bays**. |
| **Stopped vehicles now** | Dots for vehicles currently stopped: green = in a loading bay, amber = on the footpath, red (pulsing ring) = double-parked. |
| **Vehicle trails** | Moving delivery vehicles with short trails, coloured by type: LCV, goods three-wheeler, medium truck, cargo bike or handcart. |
| **Background traffic** | Dots representing ordinary traffic. Their number and speed follow the modelled flow; their exact positions are illustrative. |
| **Shops and businesses** | Delivery destinations, sized by how many deliveries they get per day. |

> **💡 Concept: double-parking and blockage.** A vehicle stopped in the lane takes away part of
> that road's capacity: more for a big truck, less for a cargo bike. When capacity drops, travel
> times rise. KerbIQ calculates this with a standard traffic-engineering formula (the **BPR
> function**) and a **blockage factor** per vehicle type.

### The Results panel (right)
- **Now:** live charts for the current 5 minutes: double-parked vehicles, loading-bay use, trips
  started, corridor speed.
- **Whole day:** totals for the day:
  - **Deliveries completed**
  - **Parked legally** (%)
  - **Double-parking** (vehicle-minutes)
  - **Mean delay** (seconds per vehicle)
  - **Vehicle-hours lost**
  - **CO₂**
  - **Fines issued**

> **💡 Concept: seed.** A simulation has randomness: exactly when each delivery arrives, which
> option a driver picks. A **seed** is the number that fixes that randomness, so a run can be
> repeated exactly. Replay shows **one** seed (one possible day). Other screens average **many**
> seeds (20 days) to remove the luck of a single day.

### Running a scenario yourself
1. Pick a scenario in the top-bar picker.
2. Press **Run**. The button shows **Simulating…** with progress; a single day takes seconds.
3. The new run loads automatically.

---

## Part 5: Kerb Inspector: one bay up close
**Click any kerb bay on the map**, or one of the **busiest bays** in the Layers panel. A drawer
opens on the right (a sheet on phones) with:
- **bay facts:** length, how many vehicles fit at once, and how many simulated days the statistics cover;
- **Stops per day** and **Kerb revenue** (if the bay is priced);
- **Double-parked / Footpath parking on this street:** illegal stopping on the same street
  segment as the bay;
- **Occupancy on the replayed day:** a timeline of each stop (hover a block for details);
- **class-mix donut:** which vehicle types used the bay, in minutes per day;
- **hour-by-day heatmap:** each row is one simulated day, each column an hour; darker means busier.
  Look for hours that are busy on every day.

### "What if I convert this bay?"
At the bottom of the Inspector:
- **Make it no-stopping:** remove this loading bay;
- **Charge ₹20/h:** put a price on it;
- **Make it a loading bay:** for a no-stopping kerb.

Each button creates a **draft in the Policy Lab** with that single change, ready to run and compare.

> **⚠️ Keep in mind.** The model doesn't tie an illegal stop to one exact bay, so double- and
> footpath-parking are counted for the whole **street segment** the bay is on.

Close the Inspector with **Esc** or the **×**.

---

## Part 6: Policy Lab: designing a policy
Select **Policy Lab**. You'll see:
- **Presets** (left): ready-made scenarios. Press **Load** to start from one.
- **Scenario builder** (middle): name, description and the **Policy components**.
- **Run history** (right): your previous runs.

### The policy components
Select **Add a policy component** to add any of these. Each has settings with allowed ranges,
checked as you type.

| Component | The idea in one line |
|---|---|
| **Static loading zones** | Dedicate *n* loading bays, chosen where demand is highest or where illegal parking is worst. |
| **Flex zones (time of day)** | Bays whose rules change by time: freight only in the morning, priced later. |
| **Bay reservation** | Drivers book a slot in advance; some don't show up. |
| **Dynamic kerb pricing** | The price goes up when bays are busy and down when they're empty, aiming for a target occupancy. |
| **Off-peak incentive** | A discount that moves some deliveries out of the busy hours. |
| **Micro-hub** | Consolidate some deliveries at a hub and finish them by cargo bike or handcart. |

Also:
- **Enforcement:** patrol intensity, fine amount and number of patrol units; tick **Override** to change them.
- **Individual bay changes:** edits to specific bays, e.g. from the Kerb Inspector.

### Running it
1. Fix anything highlighted in red; the Run button explains what's wrong.
2. Choose the number of **Seeds** (more seeds = more reliable averages, but slower).
3. Press **Run scenario**. The progress ring shows the days completed.
4. When it finishes, open it in **Replay** or **Compare**.

If you navigate away with unsaved edits, the Lab asks whether to **Stay and keep editing** or leave.

> **💡 Concept: why combine policies?** Policies interact. Extra loading bays help most if drivers
> are discouraged from double-parking (enforcement) and if some deliveries move to quieter hours.
> The **Compare** screen shows how much each part of a package contributes (Part 7).

---

## Part 7: Compare: did the policy help?
Select **Compare**. Choose **A (status quo)** and **B (policy)** at the top, e.g. *baseline (20
seeds)* and *combined example (20 seeds)*.

You'll see:
- **two synchronised maps:** move one and the other follows. Play both with the shared timeline.
- **Difference, B − A:** cards for each indicator showing the change, a **± range** and a verdict
  (*better*, *worse* or *no clear change*).
- **Cost of inaction:** what keeping A instead of B costs, in rupees, up to the current time,
  split into delay (value of time), extra fuel and fines forgone. **How this is calculated**
  explains the formula.
- **What each component contributes:** a waterfall chart splitting the package's total effect
  into its parts (static zones, pricing, off-peak, enforcement). Use the drop-down to change the
  indicator, or **Table** to see the numbers.
- **Impact report** (top right): opens Part 9's report for this pair.

> **💡 Concept: paired comparison and the "±" (confidence interval).** A and B are run on the
> *same 20 simulated days* (same seeds), so the comparison is like-for-like. The **±** is a 95%
> confidence interval: if the difference is larger than the ±, the effect is very unlikely to be
> luck. Otherwise the card says **no clear change**.

> **💡 Concept: Shapley contributions.** When parts of a package interact, "how much did each part
> do?" has no single obvious answer. KerbIQ runs **every combination** of the parts (16 for 4
> parts) and averages each part's added effect over all orders. This is the **Shapley value**
> from game theory, and its contributions add up exactly to the total.

---

## Part 8: Pareto Explorer: the best trade-offs
Select **Pareto**. This shows the results of an **automatic policy search**: the computer tried 80
policy combinations, each on 3 days, and kept the ones that are best on some trade-off.

> **💡 Concept: Pareto-optimal.** A policy is **Pareto-optimal** if no other policy is better on
> *every* goal at once. There is no single "best" policy: one cuts double-parking most, another
> is cheapest, another fairest. The Pareto set is the menu of sensible choices; picking from it
> is a value judgement for decision-makers.

The goals optimised:
- mean delay;
- CO₂e;
- double-parking;
- net city benefit (higher is better);
- dwell-time inequality.

All within a **budget cap** of ₹20,000 per day.

How to use it:
- **Scatter plot:** each dot is a tried policy. **Filled dots** are Pareto-optimal; **hollow
  dots** are dominated. Colour shows inequality, size shows kerb revenue. Hover for details;
  **drag a box** to filter.
- **Parallel coordinates** (bottom): each line is a policy crossing every goal and cost axis.
  **Drag along an axis** to keep only policies in that range, e.g. low cost.
- **Replay trial order:** re-animates the search, trial by trial.
- **Clear filters** resets; **Table** shows everything as numbers.
- **Click a policy** to see its settings in **Pick a policy**. Then select **Replay this policy**
  to watch it on the map, or **Open in Policy Lab** to tweak it.

---

## Part 9: Impact Report: the one-page summary
Select **Report** (or **Impact report** on Compare). It's written for decision-makers:
- **Results, B compared with A:**
  - Net city benefit (₹/day)
  - Vehicle-hours saved
  - CO₂e avoided
  - Equity change
  - Double-parking avoided
  - Legal parking gained

  Each comes with its **±** range, a verdict and the p-value.
- **Programme cost:** what each part of the policy costs per day.
- **Scenario cards:** exactly what was run: seeds, settings hash, scenario hash and code version,
  so anyone can reproduce it.
- **Method, Limitations, Assumptions:** taken directly from the project's documentation.
- **Download PDF:** uses your browser's print dialog. Choose **Save as PDF**. The page is laid out
  for A4 automatically.

> **💡 Concept: net city benefit.** Kerb revenue + fines − programme cost − (vehicle-hours lost ×
> value of drivers' time). It turns the effects into one rupee figure.
>
> **⚠️ Keep in mind.** Programme costs are placeholder assumptions until real BBMP/BTP cost data is
> added, so treat the sign of this figure with care. In the demo data, the combined package
> greatly reduces double-parking but has a **negative** net benefit, mainly because of its
> programme cost.

---

## Part 10: Demo Mode: the cinematic tour
Select **Demo**, then **Play**. It runs six scripted scenes with camera moves and captions:

| Scene | What it shows |
|---|---|
| **Peak hour on Commercial Street** | The baseline's double-parking and footpath parking at peak. |
| **What doing nothing costs** | The cost-of-inaction counter. |
| **Apply a policy** | Loads the combined package in the Policy Lab. |
| **Side by side** | Baseline versus policy, synchronised. |
| **Searching for better policies** | The Pareto search. |
| **Ask the Copilot** | A question and the figures it would draw on. |

Every number in the captions is read from the simulation results; none are typed in.

Controls:
- **Space** pauses;
- **← / →** change scene;
- **Esc** exits.

It respects your system's **reduced motion** setting (cuts instead of camera flights).

---

## Part 11: Policy Copilot: asking questions in plain English
Select **Copilot** (top bar) on any screen. A panel opens on the right; on phones it fills the
screen.

### What you can ask
- *"How does the combined package compare with the baseline?"*
- *"Which kerb bays are busiest in the baseline?"*
- *"What did the optimiser find?"*
- *"What if we add 30 loading bays where illegal parking is worst?"*
- *"Price loading bays dynamically up to ₹60 an hour, and run it."*

Or select one of the **Try asking** suggestions.

### What happens when you ask
You'll see the steps live: *Validating scenario*, *Running simulation*, *Comparing runs*, and so on.
1. If your question describes a policy, the Copilot **proposes a scenario**, shown as a card.
   Select **Run 5 seeds** to simulate it, or **Open in Lab** to edit it.
2. It answers with a **Headline**, three **Findings**, **Trade-offs** and **Caveats**.
3. Every number has a small **[n]** footnote. Open **Sources** to see exactly which result field
   it came from.

> **💡 Concept: why you can trust the numbers.** AI language models sometimes invent numbers.
> KerbIQ **checks every number** in the Copilot's answer against the actual simulation results
> before showing it. If any number can't be traced, the Copilot rewrites once. If it fails again,
> you get an **Automatic summary** built only from the results, with an amber note explaining
> why.

### What it won't do
- **Questions outside the model** get an explanation instead of a guess. For example: *"what if
  it rains"*, accidents, festivals, the metro, other neighbourhoods.
- **Values outside tested limits** (e.g. ₹5,000 an hour) make it ask you to choose something
  within range.
- **Never paste passwords or keys.** Messages that look like credentials are blocked and not sent.

### Modes
- **Live · *model name***: answering with the configured AI model. Answers can take 1–2 minutes
  on free AI tiers.
- **Recorded answers only (not live)**: no AI model is available. Suggested questions replay
  **real recorded answers**, clearly labelled *"Recorded response, not live"*.

---

## Part 12: About, accessibility and settings
- **About** (top bar): what KerbIQ is, data credits (© OpenStreetMap contributors, map tiles by
  OpenFreeMap/OpenMapTiles), and every software library with its licence.
- **Keyboard:**
  - **Tab** moves through every control, with a visible focus ring;
  - **Skip to main content** appears on the first Tab;
  - **Esc** closes drawers and the Copilot.
- **Colour-blind-safe colours** (bottom of the Layers panel): switches the status colours to a
  palette that stays distinguishable for the common types of colour blindness.
- **Low-power mode** (same place): fewer traffic dots, shorter trails, no pulsing. Use it on older
  laptops or to save battery.
- **Reduced motion:** if your computer is set to reduce motion, KerbIQ uses cuts instead of
  animations.

---

## Part 13: Exercises: explore the whole app
Work through these in order; each takes 5–10 minutes and builds understanding.

1. **Read the baseline day.**
   - In Replay, load the demo and play from 06:00 at 60×.
   - When is double-parking worst (red band)?
   - Pause there and zoom to Commercial Street. Which vehicle types are double-parked?
2. **Find the pressure points.**
   - Open the busiest bay from the Layers panel. Which hours are busy on every simulated day
     (heatmap)?
   - How much illegal parking is on that street?
3. **Change one bay.**
   - In the Inspector, select **Make it no-stopping**.
   - In the Lab, run it with 5 seeds, then compare it with the baseline.
   - Did removing one bay matter? Why might it not?
4. **Build a package.**
   - Start from **baseline** in the Lab.
   - Add **Static loading zones** (illegal-first) and raise **Enforcement**.
   - Run with 10 seeds and compare. Which indicators improved, and which got worse?
5. **Understand contributions.**
   - On Compare (baseline vs combined), study **What each component contributes**.
   - Which part does most of the work against double-parking?
6. **Pick from the trade-off menu.**
   - On Pareto, drag the **Programme cost** axis down to cheap policies, then the
     **Double-parking** axis to low values.
   - Open one survivor in the Lab and replay it.
7. **Write the summary.**
   - Open the Impact Report for your best comparison and save it as a PDF.
   - Read the Limitations section aloud. Could you explain each one to a supervisor?
8. **Ask the Copilot.**
   - Ask it to explain your package's trade-offs.
   - Then try an out-of-scope question (*"what if it rains?"*) and see how it responds.

---

## Part 14: How to read the numbers honestly
- **Compare, don't predict.** The strength of KerbIQ is ranking policies under the same
  assumptions, not forecasting exact future values on the real street.
- **Look at the ± range.** If the ± is larger than the change, treat it as *no clear change*.
- **One seed is one possible day.** Replay is for understanding *how* things happen; use the
  20-seed comparisons for conclusions.
- **Key limitations** (full list in `docs/LIMITATIONS.md`):
  - **Calibration targets:** the model was tuned to published figures, not yet to local field counts.
  - **Generated kerb:** the kerb layout is generated (6 m segments, about 60% legal), not surveyed.
  - **Light demand:** demand is light compared with the number of bays, so price-based policies
    (dynamic pricing, flex zones) show little effect.
  - **Placeholder costs:** programme costs are placeholders, so net city benefit can change sign
    with real costs.
  - **Not modelled:** pedestrians, weather, incidents and events.

---

## Part 15: Troubleshooting and FAQ

**The site says it can't reach the server.**
The API isn't running, or (online) is still waking up from sleep. Wait a minute and reload. Locally,
start it with `make dev`.

**I'm sent back to Sign in.**
Your session ended: it lasts 12 hours, or until you close the tab. Sign in again.

**"Too many sign-in attempts".**
Wait one minute; it protects against password guessing.

**The map is blank or grey.**
Without internet, KerbIQ switches to an offline map of the study area (no street names), and a
note says so. With internet, reload the page.

**A new run takes long or fails.**
A day takes about a second on a laptop, but online free servers are much slower. The error message
says what failed; try fewer seeds.

**The Copilot says "Recorded answers only".**
No AI model is configured or reachable. Ask the administrator to set the `KERBIQ_COPILOT_*`
settings. Everything else works without it.

**The Copilot answer has an amber "Automatic summary" note.**
The AI's wording contained a number that couldn't be traced to results, so KerbIQ replaced it with
a summary built only from the results. Those numbers are reliable.

**Why is the net city benefit negative for a policy that clearly helps?**
It subtracts programme costs, which are currently placeholders (Part 9). Look at the individual
indicators as well.

**Can I use KerbIQ for another street?**
Not directly. The model is calibrated for this study area; another area needs new data
(`make data`) and local calibration.

---

## Part 16: Glossary
| Term | Meaning |
|---|---|
| **Kerb (curb)** | The road edge where vehicles stop. |
| **Bay** | A managed kerb segment (about 6 m) with capacity, allowed vehicles and price. |
| **Loading bay** | A bay where delivery vehicles may stop legally. |
| **No-stopping kerb** | Kerb where stopping is not allowed. |
| **Double-parking** | Stopping in the traffic lane; reduces that road's capacity. |
| **Footpath parking** | Stopping on the pavement. |
| **Dwell** | How long a vehicle stays stopped. |
| **Blockage factor** | Share of a road's capacity a double-parked vehicle removes. |
| **Flex zone** | A bay whose rules change by time of day. |
| **Compliance / parked legally** | Share of deliveries that used a loading bay. |
| **Vehicle-minutes of double-parking** | Total minutes vehicles spent double-parked in a day. |
| **Delay** | Extra travel time compared with driving at the reference speed. |
| **Vehicle-hours lost** | Total delay of all delivery vehicles, in hours. |
| **CO₂e** | Greenhouse-gas emissions from driving and idling. |
| **Gini (dwell inequality)** | 0 = everyone stops for similar times; higher = more unequal. Used as an equity indicator. |
| **Net city benefit** | Revenue + fines − programme cost − value of time lost (₹/day). |
| **Scenario** | One set of kerb rules to simulate. |
| **Baseline** | Today's situation, used as the reference. |
| **Seed** | Number that fixes a run's randomness; one seed = one simulated day. |
| **Confidence interval (±)** | Range that likely contains the true average effect (95%). |
| **Paired comparison** | Comparing two scenarios on the same simulated days. |
| **p-value** | Chance of seeing a difference this large if there were no real effect; small = convincing. |
| **Shapley value** | Fair split of a package's total effect among its parts. |
| **Pareto-optimal** | Not beaten on every goal by any other option. |
| **NSGA-II** | The genetic algorithm used to search for Pareto-optimal policies. |
| **BPR function** | Standard formula for how travel time rises as a road fills up. |
| **Digital twin** | A model of a real system used to test changes safely. |
| **Copilot** | The AI assistant; it may only use numbers computed by the simulation. |

---

*More detail: [README](../README.md) · [Model and equations](MODEL.md) · [Limitations](LIMITATIONS.md) · [Validation](VALIDATION.md) · [Deployment](DEPLOY.md)*
