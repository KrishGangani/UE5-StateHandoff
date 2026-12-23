# 08 · Debugging And Profiling: StateHandoff

**Status:** only the section on the Showcase recording (below) is written; the debugging guide is not (the project was closed at v1, 2026-11-21). The debugging aids that exist: the checker's incident report per run (`Saved/SHRuns/<run>_incidents.csv`, one line per incident with its last transition), the CSV categories `SHWorkload` and `StateHandoff`, and `Tools/class_table.py` (`05`).

**Will contain:** How to see the system working: the checker's counters and incident log, the StateHandoff CSV category, Mass's own counters (MassActors), Unreal Insights with the Mass trace (MassInsights) for flip frames, mass.LogArchetypes and obj list for memory, the sh.Debug view. Exact commands for UE 5.8.4.

---

## Showcase media: how the real-time capture was checked (Stage B, 2026-12-23; media only)

Nothing in this section is a result of the project. These are checks that the **recording** is honest and smooth. The live numbers in the gameplay video are that run's own, on one PC that also renders and records, and the picture says so; every number in a caption or on a card is from `09`.

**Why a real-time capture at all.** The Movie Render Queue shots are rendered slower than real time, and debug canvases don't draw in them. The recording shows the packaged Showcase build (`Build_Showcase\`) running at 60 fps, with the method and its live counts on screen, once without a hand-off and once with StateHandoff: two runs of the same schedule, joined with a plain cut. The bench package `Build\` is not used and not changed.

**What made the frame pacing even.** Settings first found on UE5-AnimEventClock's capture (`capture_gameplay.py`):
- **The timer policy** (`SetProcessInformation`, `IGNORE_TIMER_RESOLUTION` off). The engine's frame limiter sleeps with a 1 ms timer; Windows 11 may ignore that request for a covered window, and a 60 fps cap then gives a 17/17/29 ms cycle.
- **The window on top**, so nothing covers it.
- **The recorder at high priority**: a recorder that is scheduled late loses frames the game did present.
- **No other queued job running**: the take holds both job queues of this PC (`tools\capture_exclusive.py`).
- **`DisableAllScreenMessages`**: the engine's own warnings stay in the log and out of the picture.

**A trap in the status lines.** `UDebugDrawService` hands over a canvas that belongs to no world: `Canvas->GetWorld()` is null, so a check against it hides the lines for ever. The player controller tells which world is drawn (`05` H2).

**The two takes used** (CPU-lane job `20261223_235838_b3180d`, 2026-12-24; packaged Showcase, 1920×1080 window, 67 % screen percentage, high instead of cinematic scalability levels, at most 4 lanterns with shadows).

*Probe first, with the CSV profiler (700 frames after 1,200 of warm-up). Limits: GPU median at most 13 ms, frame time p99 at most 18.5 ms, no frame over 25 ms.*

| Probe | GPU median / p99 | Game thread median / p99 | Frame time median / p99 | Frames over 25 ms |
|---|---|---|---|---|
| 1 | 6.83 / 9.48 ms | 7.54 / 55.18 ms | 17.04 / 60.37 ms | 134 of 700 |
| 2, after 150 s of rest | 7.00 / 12.95 ms | 5.94 / 26.80 ms | 16.66 / 33.33 ms | 26 of 700 |

**Both probes missed the limits.** The GPU was not the reason. In the first probe's slow frames the game thread spent on average 23 ms more than in its good ones in `Exclusive/GameThread/EventWait/PrePhysics`: it waited for worker threads. The PC's CPU was 68–100 % busy whenever it was measured, with programs that have nothing to do with this project (a virus scan and another program's compiler). Such work can't be stopped from here, so the runs were recorded anyway and judged by their own held frames. `capture_gameplay.py` now waits up to five minutes for a quiet CPU before a take; it did not get one, and says so in its log.

*The takes, 22.5 s of each (1,350 output frames), counted from the packet timestamps:*

| Take | Frames held | Longest hold | Rule: under 2 %, no 3 repeats in a row |
|---|---|---|---|
| Without a hand-off | 14 = 1.04 % | 2 frames | passes |
| With StateHandoff | 26 = 1.93 % | 3 frames (2 repeats in a row), 49 ms | passes, narrowly |

**The second recording started late.** The recorder should begin 17 s into the schedule. On the loaded PC it began about 23 s later than that in the second take. The switch counter on screen gave it away: it read 306 where the first take read 152. Matching the rocks in both recordings gives a constant offset of 22.93 s (±0.02 s over 3 s of common picture). So the takes are not "the same seconds side by side". They are trimmed so that the second begins at the moment of the schedule at which the first ends (`make_videos.py`, `HALVES`): the camera and the crowd go on across the cut. The before/after frames are the two frames at that cut.

**Read this as:** the recording is honest but not perfectly smooth, and its small stutters say nothing about StateHandoff: the frame time of a loaded PC is not a result.
