# CITYSWARM — Traffic Routing & Prediction Simulator

[Tagged release: v0.3-preview](https://github.com/anchit77702/Quantum-Inspired-Intelligent-Traffic-Route-Optimization/releases/tag/v0.3-preview) — Download the recovered Python simulation source.

**Constraint-Driven Algorithmic Traffic Prediction** | Python · Tkinter · Pillow

A synthetic-city research prototype exploring intelligent traffic routing, developed in the context of the team's Smart India Hackathon problem SIH26137.

## Run the recovered v0.3 preview

Requires Python 3.10+ with Tkinter (standard on Windows Python installations).

```bash
git clone https://github.com/anchit77702/Quantum-Inspired-Intelligent-Traffic-Route-Optimization.git
cd Quantum-Inspired-Intelligent-Traffic-Route-Optimization
python -m pip install -r requirements.txt
python main.py
```

Choose **Run** to start the simulation. The world clock, day and weather controls change demand; the two route-test buttons place a highlighted vehicle on the road network. Select the same origin and destination when comparing modes. The optional original city-map image is not distributed here; the preview renders the road network and markers on a schematic background.

## Simulation snapshot

![CITYSWARM synthetic weekday traffic state](docs/simulation-snapshot.svg)

This schematic is generated from the recovered simulator's actual state at Monday 07:50:30 after 30 one-second updates; it is not a UI screenshot or live city data.

## What it explores

- 25 junctions, 47 road connections, 6 independent fixed-time traffic signals.
- 24 residential blocks with 5 households each: 120 persistent vehicles.
- Synthetic school, office and leisure traffic waves driven by calendar, clock, weather and household profiles.
- A 20-minute look-ahead road-load forecast, shown through dashed overlays.
- Conventional and forecast-informed graph routing, with a highlighted test car and sampled travel/distance/wait metrics.

```mermaid
flowchart LR
  A[City graph and households] --> B[Schedule and demand model]
  C[Clock, calendar and context] --> B
  B --> D[Predicted road loads]
  E[Independent traffic signals] --> F[Route planner]
  D --> F
  F --> G[Vehicle simulation]
  G --> H[Map and comparison metrics]
  G --> D
```

## Verification

The original v0.3 source archive was recovered and its ZIP integrity checked. This public preview adds an optional map fallback and fixes parked-vehicle dispatch, midnight demand refresh and highlighted-vehicle handling.

Run `python smoke_test.py` for the repeatable core checks. The recovery smoke test passed on Windows with Python 3.10 and Pillow 12.3: all 1,250 ordered junction/mode route combinations, 120-vehicle fleet, office-wave demand (85 trips in the sampled initial scenario), map fallback, highlighted-car lifecycle and midnight refresh.

This is a core-logic smoke test, not a visual playtest or a scientific performance benchmark. The coarse simulation timestep and sampled metrics are prototype approximations. The later Pygame dashboard version is not included; its source archive has not been recovered.

## Research scope

The current route solver is **forecast-weighted Dijkstra**, not a finished quantum-inspired metaheuristic. The original goal is to evaluate such candidate algorithms against conventional baselines with deterministic demand, fixed signal conditions and common metrics. No real-city validation, competition award or deployment claim is made.

Team research prototype and portfolio record. Source publication does not imply a permissive software license.
