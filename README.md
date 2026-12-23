# P09 · StateHandoff: gameplay state that survives LOD switches

**Author:** Krish Gangani · [github.com/KrishGangani](https://github.com/KrishGangani)

**Domain:** Large-scale gameplay architecture · data-oriented design · **Difficulty:** ★★★★★ · **Engine:** UE 5.8.4

> **Status: v1 complete (2026-11-21).** The workload, the invariant checker, four baselines and a minimal StateHandoff (the commit-time hand-off) are built, tested (12 automation tests) and packaged with 0 warnings. The numbers below come from **single 30-second functional runs**, not the planned measurement batches, which were cancelled when the project was closed; what is unmeasured is marked in [09](Explanation/09_Testing_And_Benchmarks.md). The success criteria were fixed before any code.

| Phase | 1 Problem | 2 Research | 3 Architecture | 4 Foundation | 5 Implementation | 6 Explanation | 7 Testing | 8 Profiling | 9 Review | 10 Portfolio |
|---|---|---|---|---|---|---|---|---|---|---|
| State | ✓ | ✓ | ✓ final | ✓ | ✓ v1 (S1–S3a in full, S4–S5 minimal, S6–S8 not built) | ✓ | functional runs | not run | per step | ✓ concise; charts, Showcase stills and videos (2026-12-23) |

---

## Problem statement

Unreal's Mass framework switches each agent between a full **actor**, an **instanced mesh** and **nothing** as its level of detail changes. The engine carries the agent's position, movement and orientation across every switch. It does not carry the state that actor-side systems keep: health, cooldowns, AI memory, reserved interaction slots. Each project hand-writes that hand-off per actor class, and nothing checks it. Epic, on its Gameplay Ability System with Mass: "There are issues with needing to track the state of the ASC, effects, abilities, and stats persist between LOD changes since Actor representation changes." Details: [Explanation/01_Problem_Analysis.md](Explanation/01_Problem_Analysis.md).

## What already exists (and what Phase 2 changed)

- The engine's translators copy **only spatial data** (transform, location, orientation, velocity, capsule transform). Verified in the 5.8.4 source; the one other translator, for BehaviorTree, is an empty stub.
- State owned by Mass-native systems (Mass StateTree, Mass Smart Object claims) **already survives** a switch, so it is out of scope.
- The engine offers **hooks** (spawn callbacks, pooling callbacks, trait initializers), and Epic published a hand-written "hydrate in `BeginPlay`, dehydrate in `EndPlay`" pattern in 2026 (the PersistenceLab sample). This project credits it and measures it as a baseline.
- What is still missing, among the public sources reviewed: an explicit **ownership contract** tied to the representation **commit** (Mass decouples actor lifetime from the representation: queued and budgeted destruction, pooling without `EndPlay`, kept-disabled actors), a **generic** hand-off, an **automated checker**, and a **controlled measurement**. The gap is medium for the mechanism and strong for the contract, checker and measurement. Details: [Explanation/01b_Research_Findings.md](Explanation/01b_Research_Findings.md) §6.

## Engineering approach

Each state field declares its owner: the actor while the entity is **bound** to an enabled actor, the entity otherwise. A Mass processor that runs right after the engine finalises the representation moves ownership (capture actor → entity, restore entity → actor) through one generic, reflection-based path. It does not yet cover two releases it can't see in time, an immediate template swap and an actor destroyed by gameplay while bound; paths for both are designed, not built. An **invariant checker** replays the same gameplay events on an independent reference model and classifies every mismatch as lost, duplicated, corrupted, or a reservation double-held or leaked. Injecting faults on purpose to test the checker is planned, not built. Details: [Explanation/02_System_Architecture.md](Explanation/02_System_Architecture.md).

## Success criteria (targets, defined before implementation)

| # | Criterion | Target |
|---|---|---|
| SC1 | Divergence incidents per 1,000 transitions, StateHandoff | **0**, over ≥ 20,000 transitions per config per batch (95% upper bound reported) |
| SC2 | The checker detects injected faults | 100% of injected faults detected |
| SC3 | The problem is real | At least one established pattern shows > 0 incidents; if none does, that is reported plainly |
| SC4 | Hand-off cost per transition | median ≤ 2 µs, p99 ≤ 10 µs |
| SC5 | Frame spikes during mass LOD flips | p99 ≤ stock + 0.5 ms; no extra frames > 33.3 ms |
| SC6 | Steady-state overhead | ≤ +0.10 ms game thread at N = 4,000 |
| SC7 | Memory per agent | bookkeeping ≤ 32 bytes per entity; a full table per representation |
| SC8 | Lifetime safety | 0 crashes, ensures or errors |

Full definitions and reasons: [01_Problem_Analysis.md §6.4](Explanation/01_Problem_Analysis.md).

## Architecture diagram

![Who owns the state at a switch, without and with StateHandoff](Media/architecture.png)

Final (v1.0): [Explanation/02_System_Architecture.md](Explanation/02_System_Architecture.md) §5–6 (mermaid).

## Results (single functional runs)

The same workload in every configuration: 4,000 Mass agents, a camera that orbits and jumps between two hot spots every 4 s, seeded gameplay events on every agent, and an independent checker that compares each agent's state with a reference model after every frame.

![Divergence incidents per 1,000 transitions](Media/incidents_per_1000.png)

| Configuration | Transitions | Incidents per 1,000 | Batch |
|---|---|---|---|
| B0 stock (state on the actor) | 30,117 | 978.0 | `s5_sh` |
| B1 Epic's lifecycle pattern, pooling off | 30,092 | 524.0 | `s3a_p0` |
| B1 Epic's lifecycle pattern (pool-aware), pooling on | 30,117 | 0 | `s3a_p1` |
| B2 per-frame mirror + push on spawn | 30,115 | 1.96 | `s5_sh` |
| B3 entity-owned (no actor copy) | 30,117 | 0 | `s3a_b3p1` |
| **SH StateHandoff** | **29,871** | **0** (95% upper bound ≈ 0.10) | `s5_sh` |

All with pooling on unless stated, checker on, one 30 s run each. Why B1 depends on pooling: Mass destroys released actors in a time-sliced queue, so `EndPlay` can come frames late; with pooling, every queued actor is pooled in the release frame and a pool-aware `PrepareForPooling` runs in time ([09](Explanation/09_Testing_And_Benchmarks.md), S3a).

![p99 frame time in flip windows](Media/flip_p99_frame_ms.png)

In the 60 frames after each camera flip, SH's p99 frame time was 6.29 ms against B0's 6.02 ms (+0.27 ms, inside SC5's 0.5 ms bound), with no frame above 8.3 ms. That run had the checker on, so it is indicative, not a timing result. StateHandoff's own processor took 0.036 ms per frame at the median and 0.243 ms at p99 for 4,000 entities.

**Success criteria** ([09](Explanation/09_Testing_And_Benchmarks.md) has the full table): SC1 ✅ for pooling on (one run); SC3 ✅; SC5 ✅ indicative; SC8 partial; **SC2, SC4, SC6, SC7 not measured** (fault injection, per-transition timing, the parked timing run and the memory dump were not built or run).

Raw data and protocol: [Benchmarks/](Benchmarks/README.md).

## Showcase

![A procession of lantern bearers on a moonlit shore, walking through a ring of light](Media/Screenshots/Annotated/01_overview_annotated_web.jpg)

| Before: the state lives on the actor | After: StateHandoff |
|---|---|
| ![](Media/Screenshots/Raw/03_ring_before_web.jpg) | ![](Media/Screenshots/Raw/02_ring_after_web.jpg) |

320 walkers carry lanterns along a shore under a full moon. Inside the ring of light each one is a full, animated actor; outside it is an instance of a low-polygon mesh, and only its Mass entity exists. Crossing the ring is the switch.
- **The lantern's colour** is the walker's AI memory (alert level). Without a hand-off the new actor starts from its defaults, and the lantern goes out.
- **The ring at its feet** is its health. It turns red when the checker finds a state that differs from the expected one.
- The scene runs the project's own processor, subsystem, router and checker. **One part is staged:** a director script decides who is inside the ring, in place of Mass's LOD ([05, Part H](Explanation/05_Line_By_Line_Code_Explanation.md)). It is a separate map; the bench package doesn't contain it.
- **Videos:** `StateHandoff_Cinematic_1440p.mp4` (2560×1440, 30 fps: Movie Render Queue shots, the bench card and a real-time clip) and `StateHandoff_Gameplay_1080p60.mp4` (two real-time runs of the same schedule, without a hand-off and then with StateHandoff; the second begins where the first ends). They are not in git; they are in the portfolio's shared drive folder.
- **Stills:** 13 at 3840×2160 (16 samples), 6 of them annotated; the 1920 px copies are in [Media/Screenshots](Media/README.md).

**Honesty note.** The Showcase is for show and measures nothing. Every number in a caption, card or label is copied from the bench results above. The counts on screen in the real-time video are that run's own and are labelled illustrative. How the recording was checked: [08](Explanation/08_Debugging_And_Profiling.md); every job and render time: [09, Stage B](Explanation/09_Testing_And_Benchmarks.md). Art and audio credits: [CREDITS.md](CREDITS.md).

## Scope and limits

Single-player only: there is no Iris path for Mass entity replication in UE 5.8.4 (verified in the source). Mass is **Experimental** and was restructured in 5.7 and 5.8, so everything is pinned to 5.8.4. CitySample is used as a reference only.

v1 limits: StateHandoff does not yet capture an actor released immediately (a template swap) or destroyed by gameplay while bound; there is no fault injection, per-transition timing or debug view; the demo's four channels stand in for GAS and blackboards. The growth path is in [12](Explanation/12_Future_Scalability.md).

## Source code

The UE project is in [StateHandoff/](StateHandoff/) (UE 5.8.4, C++):
- the reusable system is the plugin `StateHandoffCore` (it depends on the MassGameplay plugin);
- the workload, baselines and benchmark code go in the game module `StateHandoff`.

## Documentation

| File | Contents |
|---|---|
| [00_Project_Overview](Explanation/00_Project_Overview.md) | Identity, demonstration, presentation, industry relevance |
| [01_Problem_Analysis](Explanation/01_Problem_Analysis.md) | Problem, existing work, root-cause hypotheses, success criteria, measurement plan |
| [01b_Research_Findings](Explanation/01b_Research_Findings.md) | Phase 2: verified engine behaviour (UE 5.8.4), existing work, the revised gap |
| [02_System_Architecture](Explanation/02_System_Architecture.md) | Final v1.0: modules, classes, commit-time hand-off, data flow, safety rules, rejected alternatives |
| [03_Implementation_Roadmap](Explanation/03_Implementation_Roadmap.md) | The small, ordered build steps; the checker and the baselines come before the hand-off |
| [04](Explanation/04_CPP_Fundamentals.md) · [05](Explanation/05_Line_By_Line_Code_Explanation.md) · [06](Explanation/06_Unreal_APIs_And_Macros.md) · [07](Explanation/07_Common_Mistakes.md) | C++ fundamentals, line-by-line code, APIs and macros, common mistakes. `05`, `06` and `07` cover the code through S5 (v1); `04` through S3a. `05` and `06` also cover the Showcase classes and media scripts |
| [09](Explanation/09_Testing_And_Benchmarks.md) | Every check and benchmark batch, with its raw-data batch name |
| [08](Explanation/08_Debugging_And_Profiling.md) · [10](Explanation/10_Interview_Questions.md) · [11](Explanation/11_Optimization_Decisions.md) · [12](Explanation/12_Future_Scalability.md) | `10` and `12` are final and concise; `08` and `11` are short status notes: the debugging guide and the optimisation log were not written, because the project closed at v1 without the timing batches. `08` also says how the real-time recording was checked |
| [Media/README](Media/README.md) | Every chart, still and video: what it shows and where its numbers come from |
| [Phase2_Raw_Notes/](Explanation/Phase2_Raw_Notes/README.md) | The audit trail behind `01b` |
| [Research/](Explanation/Research/) | The portfolio-wide research this project draws on: job market, technical challenges, existing solutions, local engine verification |

## Folder layout

```text
P09_StateHandoff\
├── README.md        ← this page
├── Explanation\     ← 00–12, Phase2_Raw_Notes\, Research\
├── Benchmarks\      ← Raw\ + Summaries\, and the run protocol
├── Media\           ← charts, Showcase screenshots (1920 px), captions explained
├── Tools\           ← build, package, smoke; run and statistics scripts; showcase\ = the media pipeline
├── CREDITS.md       ← every CC0 asset of the Showcase, with author and source
└── StateHandoff\    ← the Unreal Engine project (.uproject, Source, Plugins, Config)
```

## License

MIT, see [LICENSE](LICENSE). Unreal Engine itself is not included and is covered by Epic Games' own license.
