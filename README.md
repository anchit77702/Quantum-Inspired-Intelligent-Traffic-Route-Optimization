# CITYSWARM — Traffic Routing & Prediction Simulator

A Python desktop simulation exploring **Constraint-Driven Algorithmic Traffic Prediction** for intelligent traffic routing. The project was developed as a prototype in the context of the team's Smart India Hackathon problem SIH26137.

## What it explores

Instead of randomly placing cars on a map, CITYSWARM models traffic demand from a synthetic city's households, destinations and schedules. Traffic signals operate independently of the route planner; the planner accounts for their delays rather than controlling them.

## Prototype milestones

- Persistent household vehicles and visible traffic waves for school, work and leisure.
- Accelerated simulation clock, with controls for changing simulation speed.
- Current and short-horizon predicted road-load visualization.
- Comparison of conventional and forecast-informed routing using travel time, distance, signal waiting and stops.
- A later experimental desktop dashboard with live map, analytics, signal status and simulation controls.

## Architecture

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

## Status

This repository documents a research prototype, not a deployed traffic management service. The early routing baseline used forecast-weighted Dijkstra; the quantum-inspired metaheuristic is a research target, not a completed or benchmarked quantum algorithm. The simulated traffic is synthetic; it has not been validated against real-city sensor data.

Source recovery and version verification are in progress. The later UI package and its exact runtime environment are not yet available in this repository.

## Next steps

- Recover and test the runnable prototype.
- Establish deterministic routing benchmarks with identical demand and signal conditions.
- Evaluate quantum-inspired candidate solvers against the conventional baseline.
- Validate scalability and prediction accuracy with repeatable scenarios.

Created as a team project; this repository is a portfolio and development record. No competition award or deployment claim is made.
