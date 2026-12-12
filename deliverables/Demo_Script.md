# Storm Toll: 10-minute presentation and demo script (3 speakers)

Open `Storm_Toll_Dashboards.twbx` and the final deck **before** your slot. Tableau takes about 30 s to load the data the first time.
Press **F7** in Tableau for presentation mode. The audience is expert: name the idiom and why it fits the data type, then the finding.

| Time | Speaker | Slides / screen | What to say and do |
|---|---|---|---|
| 0:00-1:30 | Ahmed | Slides 1-5 | Question and stakeholders; seven sources and why the data is messy; six {action, target} objectives; slide 5 maps each idiom to its lecture (parallel axes, radial, matrix vs node-link, treemap). |
| 1:30-2:45 | Ahmed | Tableau: page 1 | V1 tile grid: Louisiana darkest per resident; click **LA** to filter. V2 calendar: the Harvey week (Aug 2017). V4: heat = 10% of events but 41% of deaths. |
| 2:45-4:15 | Muhammad | Tableau: page 2 | V7 radial clock: hour is cyclic, so angle; rings ordered by circular mean hour; red = above an even clock. Outer convective rings peak 16:00-17:00; heat's midnight spike is a logging artefact. V6: night tracks cluster in the South. V5 log-log, V8 path length by EF. |
| 4:15-5:45 | Zaid | Tableau: page 3 | V10 parallel sets: follow the orange heat ribbon; a third of heat deaths are indirect (heat = 47% of all indirect deaths). Hover a ribbon: V11 highlights it (heat deaths doubled, 263 to 539 a year). V12 parallel coordinates: lines cross between exposure and lethality (rho = -0.52); click **AZ** to filter. |
| 5:45-7:00 | Ahmed, Muhammad, Zaid | Tableau: page 4 | Ahmed: V13 highlight mode (223 hurt, rarely declared counties), switch Map view to "All 9 classes"; V14 quadrants. Muhammad: V15 treemap, $33.8B of damage fell in undeclared county-years, half of it in 10 counties. Zaid: V16, major disasters take a median 59.5 days. |
| 7:00-8:30 | Ahmed, Muhammad, Zaid | Tableau: page 5 | Ahmed: KPIs (30% of 90,351 episodes are compound) and V17 matrix: seriation puts co-occurring types in red blocks on the diagonal; blue = avoid each other. Hover **Flash Flood**. Muhammad: V18 force-directed network, same row lights up; 7 communities, flash flood is the hub; distance has no units. Zaid: V19, 4+ type episodes are 3% of episodes but 48.5% of damage. |
| 8:30-9:15 | Muhammad | Slides 11-12 | Design rationale and stakeholder implications. |
| 9:15-10:00 | Zaid | Slides 13-14 | Reflection and who did what. Stop. |

Backup if Tableau is slow: the dashboard slides (6-10) contain full screenshots, so talk through those instead.
