# SimBench profiles: the time series of loads and generators

> What a SimBench profile is, how profiles enter this model, and what each class
> looks like as far as a market run sees it. How SimBench built each series is in its
> documentation, version 1.1.0, §3.5 and §4.1.5 (the full reference in the
> [overview](simbench.md)). Which networks use which profiles:
> [network catalogue](../../reference/networks.md).

Counts, means and peaks in the tables are measured from the data set the Studio reads
(scenario 0 unless stated).

## 1. What a profile is

A profile is a **normalised** time series: for every quarter hour of 2016 it gives
a factor of an element's rated power. The element (a load, static generator or
storage unit) names its profile in its `profile` column; many elements share one
profile.

$$
P_e(t) = p_{e} \cdot f_{\text{profile}(e)}(t), \qquad
Q_e(t) = q_{e} \cdot f^{q}_{\text{profile}(e)}(t)
$$

with $p_e$ the element's rated active power (`p_mw`) and $q_e$ its rated reactive
power (`q_mvar`).

| Property | Value |
|---|---|
| Year | 2016, a leap year: 366 days |
| Resolution | 15 minutes: 96 values per day, **35,136** per year |
| Scale | factor of rated power; 1.0 = rated power |
| Reactive power | loads have a P and a Q profile (`H0-A_pload`, `H0-A_qload`); generators and storage have P only |
| Tables | `load`, `renewables` (PV, wind, biomass, hydro, grids), `powerplants` (EHV plants, imports), `storage` |

Things to know when reading the numbers:

- **Peaks are not always 1.** Load profiles reach 1.0; PV profiles peak at most at
  0.63 of rated power, because panels rarely deliver their rating.
- **Q factors can be negative**: some measured loads feed reactive power back at
  times.
- **Rated power is not energy.** A household of 3 kW with H0-A draws on average
  0.19 × 3 kW ≈ 0.6 kW. The mean factors below show how far each class stays below
  its rating.
- **Time stamps.** Measurements from other years (feed-in 2011/2012, hydro 2017,
  households 2010) were moved onto the 2016 calendar, with daylight saving time
  taken into account; the leap day was filled with the mean of the neighbouring
  same weekdays (§3.5.4).

### In the Studio

The Inspect page shows profiles in two ways:

- **Factor** (the Profiles section of a network, and the Profiles tab with SimBench's
  whole catalogue): the normalised values above.
- **kW** ("Sum per profile" / "Per element"): factor × rated power of the elements
  that use the profile, as in the formula above.
- **Whole network**: every element on its profile, summed per type (demand,
  generation, storage, positive when charging) and the net demand (demand + storage −
  generation, what the network draws from upstream). A **study case** can be laid
  over it: its totals as dashed levels in the same colours, and its upstream voltage
  in the caption ([study cases](simbench.md#6-study-cases); the profiles
  never reach them, [notebook](../../../notebooks/market/simbench_study_cases.ipynb)).

Resolutions: **15 min** is the raw data; **hourly** is the mean of the four
quarter hours of each hour (the market's default step, 24 per day); **daily** is
the mean of all 96 values of a day.

## 2. How profiles enter the model

A participant sits on one bus and takes over the elements there
([placement.py](../../../core/config/placement.py)):

- its **loads**, whatever their class, add to its demand $D_t$, and its **generators**
  to its generation $G_t$ ([`profiles_from_elements`](../../../core/market/agent/der.py#L93-L125));
- a **storage unit** gives it a battery with that unit's capacity and power; the
  unit's profile is not used, because the battery is dispatched by the market's own
  rule after each clearing ([P1] eq. 16);
- the elements no participant owns are the **background**: they load the grid in the
  power flow, on their profiles or switched off (`grid.background`).

Every profile is fixed: no heat pump or charger is controlled, and the battery is a
participant's only flexibility. How a controllable device could be added:
[Adding a device](../../architecture/development/devices.md).

The thesis network, `1-LV-rural1--2-sw` (scenario 2, 2034), has 10 farm loads, 3
households, 8 heat pumps, 7 home chargers, 8 PV systems and 5 storage units.

## 3. The classes

Grouped as in SimBench's own overview (Meinecke et al., 2020, Figures 1 and 8); the
Studio classifies every profile by its name (`studio/adapters/profile_classes.py`).

| Class | Names | Profiles | Mean factor | In this model, and what to know |
|---|---|---|---|---|
| Households | `H0-A` … `H0-L` | 6 | 0.19 | Demand. Real measured series matched to the standard household profile H0; `-A`, `-B`, `-C` are different LV households |
| Commercial | `G0-A` … `G6-A` | 15 | 0.35 | Demand. G1 weekdays 8–18 h, G2 evenings, G3 continuous, G4 shops, G5 bakeries, G6 weekends |
| Agricultural | `L0-A`, `L1-A`, `L2-A`, `L2-M` | 4 | 0.31 | Demand. Even over the week, with high morning and evening peaks (L1 dairy farms) |
| Heat pumps | `Air_…`, `Soil_…` | 8 | 0.10 | Demand, uncontrolled. A simulated single-family house, highest in winter; **zero while the utility blocks heat pumps (07:45–09:30, 11:30–12:30, 16:45–19:00)**, catching up afterwards |
| Electric vehicles | `HLS_…` (home), `APLS_…` (work) | 15 | 0.01 | Demand, uncontrolled. One charging point at the power in its name (3.7–22 kW, 50 kW at work), drawn only for short times: the peakiest profiles in SimBench |
| PV | `PV1` … `PV8` | 8 | 0.07 | Generation, the only kind at LV. Hanover or Lübeck, east, south or west; peaks at 0.63 of the rating |
| Storage | `Storage_PV…_…` | 0 (scenario 0), 60 (scenarios 1, 2) | 0.10 | Not used: SimBench's battery maximises the self-consumption of its PV system alone, which our market's trades would contradict |
| Wind, biomass, hydro | `WP…`, `BM…`, `Hydro…` | 20 | 0.29–0.36 | MV and above only |
| Other standard loads | `BL-H`, `WB-H` | 2 | 0.52 | HV-size band load; not at LV |
| Conventional plants, imports | `pp_…`, `imp0`, `imp1` | 320 | 0.22, 0.39 | EHV only |
| Aggregated grids | `lv_…`, `mv_…`, `hv_…`, `HS…` | 60 | 0.15–0.53 | The background of MV and higher networks: an MV load `lv_semiurb4` is a whole neighbourhood |

The whole catalogue has **458 profiles in scenario 0** and **518 in scenarios 1
and 2**: the difference is the 60 storage profiles.

## 4. Where the data differs from the documentation

Found while writing this page, by comparing the documentation (v1.1.0) with the
profiles the `simbench` package ships. The data is what the Studio uses.

| Topic | Documentation says | Data has |
|---|---|---|
| Ground-source heat pumps | only parallel operation (§3.5.2) | profiles named `Soil_Alternative_1/2` |
| Wind profiles | table of sites lists `WP1` … `WP11` (Table 4.7) | 12 profiles, `WP1` … `WP12` |
| Feed-in scale | "normalised to one" (§4.1.5) | factors of rated power: PV peaks at 0.63, not 1 |
| Aggregated grid profiles | "normalised to one" (§4.1.5) | peaks of 0.95 (load) and 0.92 (generation) |
| Storage profiles | active and reactive power series (§4.1.5) | active power only |
| Storage profiles per scenario | — | none in scenario 0; 60 in scenarios 1 and 2 |

The documentation's wording "normalised to one" most likely means "relative to the
rated power", which the data follows; the other rows are open.
