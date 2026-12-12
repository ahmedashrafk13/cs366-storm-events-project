# Storm Toll: 10-minute presentation and demo script (3 speakers)

Open `Storm_Toll_Dashboards.twbx` and the final deck **before** your slot. Tableau takes about 30 s to load the data the first time.
Press **F7** in Tableau for presentation mode. The audience is expert: name the idiom and why it fits the data type, then the finding.
Numbers written on the charts are 2016-2025 baselines; say so if you change the year controls during the demo.

| Time | Length | Speaker | Slides / screen | What to say and do |
|---|---|---|---|---|
| 0:00-1:30 | 1:30 | Ahmed | Slides 1-5 | Question and stakeholders; seven sources and why the data is messy; five {action, target} objectives (O3 includes compound episodes); slide 5 maps each idiom to its lecture. |
| 1:30-2:30 | 1:00 | Ahmed | Tableau: page 1 | V1 tile grid: Louisiana darkest per resident; click **LA** to filter. V2 calendar: the Harvey week (20-26 Aug 2017, $53.0B). V4: heat is a small share of events but 41% of deaths. |
| 2:30-3:45 | 1:15 | Muhammad | Tableau: page 2 | V7 radial clock: hour is cyclic, so angle; rings ordered by circular mean hour; red = above an even 1/24 share. Thunderstorms peak at 16:00-17:00; heat's midnight spike is a logging artefact. V6: 32% of Southern tornadoes are at night but 58% of the deaths. V5 log-log, V8 path length by EF. |
| 3:45-5:00 | 1:15 | Zaid | Tableau: page 3 | V10 parallel sets: follow the orange heat ribbon (heat = 47% of indirect deaths). V11 compares two fixed five-year windows: heat deaths 263 to 539 a year. V12 parallel coordinates: frequent crossings between exposure and lethality suggest an inverse rank relationship; Spearman rho = -0.52 measures it. Click **AZ**. |
| 5:00-6:15 | 1:15 | Ahmed, Muhammad, Zaid | Tableau: page 4 | Say first: this page measures declarations, not aid. Ahmed: V13 highlight mode, switch Map view to "All 9 classes"; V14 quadrants, 131 high-damage counties with no declaration. Muhammad: V15 treemap, area = undeclared dollars ($33.8B, half in 10 counties). Zaid: V16, major disasters take a median 59.5 days to be declared. |
| 6:15-8:00 | 1:45 | Ahmed, Muhammad, Zaid | Tableau: page 5 | Ahmed: KPIs (30% of 90,351 episodes are compound) and V17 matrix: seriation puts co-occurring types in red blocks; white = never together, lilac = too few to judge. Hover **Flash Flood**. Muhammad: V18 network, same node lights up; 7 communities, flash flood is the hub (8 strong links); structure fixed from 2016-2025. Zaid: V19, 4+ type episodes are 3% of episodes but 48.5% of damage. |
| 8:00-8:45 | 0:45 | Muhammad | Slides 11-12 | Design rationale and stakeholder implications. |
| 8:45-9:15 | 0:30 | Zaid | Slides 13-14 | Reflection and who did what. |
| 9:15-10:00 | 0:45 | all | buffer | Questions, or slack if Tableau was slow. |

Backup if Tableau is slow: the dashboard slides (6-10) contain full screenshots, so talk through those instead.

## Be ready to explain (one or two sentences each)

- **Lift (V17, V18).** Episodes with both types divided by the number expected if they were independent: n(A and B) x N / (n(A) x n(B)), with N = 90,259 episodes that contain at least one of the 38 retained types. 1 = chance, above 1 = strike together, below 1 = avoid each other. Pairs with 1-4 shared episodes are shown as "too few to judge".
- **Hierarchical clustering / seriation (V17).** Rows are clustered by their lift profiles with average linkage, then optimal leaf ordering flips the branches so neighbouring rows are as similar as possible. That puts co-occurring types next to each other, which is why blocks appear on the diagonal. The order is computed once for 2016-2025 and does not change with the filters.
- **Force-directed layout (V18).** Strong links (25+ shared episodes, lift 1.5+) act as springs and all nodes repel, so connected types pull together (networkx spring layout, fixed seed 366 so the picture is reproducible). Distance has no units; only grouping and connections mean something.
- **Circular statistics (V7).** Each event's hour is an angle; the circular mean hour is the direction of the mean vector and R (0-1) its length, i.e. how concentrated in the day the hazard is. Thunderstorms: mean 16.7 h, R = 0.53. The rings are ordered by circular mean hour.
- **Normalized axes (V12).** Each of the six per-capita rates is log-transformed, then min-max scaled from the lowest state (bottom) to the highest (top), so axes with different units share one height. If every state had the same value the axis is drawn at mid-height (no division by zero).
- **Declaration vs assistance (page 4).** A declaration is a presidential decision; aid comes later and may come from other sources. No declaration does not mean no assistance.
- **County assignment.** Multi-county forecast zones go to the most populous county; a population-weighted split changes almost nothing (Spearman 0.99, all 131 gap counties kept).
