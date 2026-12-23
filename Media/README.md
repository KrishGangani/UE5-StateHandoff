# P09 · Media

Charts and the Showcase screenshots. Every number in a chart or a caption comes from the bench: batch `2026-11-21_103723_s5_sh` (B0, B2 and StateHandoff: 4,000 agents, pooling on, checker on, one run of 30 s each), its repeat `2026-12-21_131617_s5_sh`, and the baseline batches of `s3a` ([09](../Explanation/09_Testing_And_Benchmarks.md)). The Showcase scene measures nothing.

## Charts

Drawn by [`Tools/showcase/make_charts.py`](../Tools/showcase/make_charts.py) from the committed batch summaries. To redraw them: `python -I Tools\showcase\make_charts.py`.

| File | What it shows |
|---|---|
| `incidents_per_1000.png` | State incidents per 1,000 representation switches: every configuration that was measured, with pooling on or off as marked |
| `flip_p99_frame_ms.png` | p99 frame time in the 60 frames after a camera jump: B0, B2 and StateHandoff, in both runs of the final batch |
| `architecture.png` | Who owns the state at a switch: without a hand-off, and with StateHandoff |

## Showcase screenshots

Git holds 1920 px JPGs. The full-size PNGs (thirteen stills at 3840×2160; two real-time frames at 1920×1080) are in the git-ignored `Portfolio/Screenshots/` and in the portfolio's shared drive folder. Made by [Tools/showcase/make_stills.py](../Tools/showcase/make_stills.py). The scene is a rocky shore under a full moon; 320 walkers carry lanterns along it.

**What the marks mean.** The large ring of light: inside it a walker is a full actor, outside it an instance of a low-polygon mesh. Lantern: the walker's AI memory, alert level 1 (pale candle), 2 (amber) or 3 (ember red); a lantern that is out is level 0, the default. Small ring at the feet: health (a full circle is 100 %); red: the state differs from the expected one.

**Raw** (no text added). Stills 01–13 are rendered with Movie Render Queue at 3840×2160, 16 samples (2026-12-23; render times in 09, "Stage B"). 15 and 16 are frames of the two real-time runs and are not counted as 4K stills:

| File | Shot |
|---|---|
| [01_headland_web.jpg](Screenshots/Raw/01_headland_web.jpg) | The bay, the moon and the procession |
| [02_ring_after_web.jpg](Screenshots/Raw/02_ring_after_web.jpg) | StateHandoff: the lanterns stay lit inside the ring |
| [03_ring_before_web.jpg](Screenshots/Raw/03_ring_before_web.jpg) | No hand-off, the same camera and moment: the lanterns go out at the ring, the health rings turn red |
| [04_walkers_close_web.jpg](Screenshots/Raw/04_walkers_close_web.jpg) | Walkers inside the ring, close |
| [05_among_web.jpg](Screenshots/Raw/05_among_web.jpg) | Between the walkers, against the moon |
| [06_switch_line_web.jpg](Screenshots/Raw/06_switch_line_web.jpg) | The line itself: actors on one side, low-polygon meshes on the other |
| [07_top_down_web.jpg](Screenshots/Raw/07_top_down_web.jpg) | The ring from straight above |
| [08_shore_web.jpg](Screenshots/Raw/08_shore_web.jpg) | From the water's edge towards the cliffs, without markings |
| [09_far_version_web.jpg](Screenshots/Raw/09_far_version_web.jpg) | The cheap far version close up |
| [10_lantern_close_web.jpg](Screenshots/Raw/10_lantern_close_web.jpg) | Lanterns, close |
| [11_moon_sea_web.jpg](Screenshots/Raw/11_moon_sea_web.jpg) | The moon over the sea |
| [12_before_close_web.jpg](Screenshots/Raw/12_before_close_web.jpg) | No hand-off, the camera of still 04: lanterns out |
| [13_north_web.jpg](Screenshots/Raw/13_north_web.jpg) | Looking north along the path, moonlight on the cliffs |
| [15_live_before_web.jpg](Screenshots/Raw/15_live_before_web.jpg) | Last real-time frame of the run without a hand-off. 1920×1080 |
| [16_live_after_web.jpg](Screenshots/Raw/16_live_after_web.jpg) | The same moment of the schedule in the run with StateHandoff: its first frame. 1920×1080 |

**Annotated** (Inter captions). 01–06 are drawn by `Tools/annotate.py` from [Tools/showcase/annotations.json](../Tools/showcase/annotations.json); 07, 08 and 09 by `make_stills.py`:

| File | Caption | Numbers |
|---|---|---|
| [01_overview_annotated_web.jpg](Screenshots/Annotated/01_overview_annotated_web.jpg) | A crowd that remembers. | Incidents per 1,000 switches 978 → 0; 29,871 switches |
| [02_problem_annotated_web.jpg](Screenshots/Annotated/02_problem_annotated_web.jpg) | At the ring, they forget. | B0: 978.0 per 1,000 |
| [03_after_annotated_web.jpg](Screenshots/Annotated/03_after_annotated_web.jpg) | At the ring, nothing changes. | StateHandoff: 0 in 29,871, one run |
| [04_switch_annotated_web.jpg](Screenshots/Annotated/04_switch_annotated_web.jpg) | Same walker, two bodies. | none |
| [05_cost_annotated_web.jpg](Screenshots/Annotated/05_cost_annotated_web.jpg) | A small price in the frames that switch. | p99 frame time after a camera jump 6.02 → 6.29 ms, indicative |
| [06_honest_annotated_web.jpg](Screenshots/Annotated/06_honest_annotated_web.jpg) | Zero in one run is not never. | 95 % upper bound about 0.10 per 1,000 |
| [07_live_before_annotated_web.jpg](Screenshots/Annotated/07_live_before_annotated_web.jpg) | They forget. (Frame 15) | Bench value in the caption; the values in the picture are the run's own: illustrative |
| [08_live_after_annotated_web.jpg](Screenshots/Annotated/08_live_after_annotated_web.jpg) | They remember. (Frame 16) | As above |
| [09_before_after_web.jpg](Screenshots/Annotated/09_before_after_web.jpg) | Before/after card: frames 15 and 16, each with a 1:1 detail and its live lines | Bench values under each side; the live values are illustrative |

## Videos (not in git)

In the git-ignored `Portfolio/Video/` and the portfolio's shared drive folder. Made by [Tools/showcase/make_videos.py](../Tools/showcase/make_videos.py); how the real-time part was recorded and checked is in [08](../Explanation/08_Debugging_And_Profiling.md). All files: H.264 High, yuv420p, `+faststart`, no metadata.

| File | Format | Contents |
|---|---|---|
| `StateHandoff_Cinematic_1440p.mp4` | 2560×1440, 30 fps, 66.2 s (1,986 frames), AAC 48 kHz, 133.1 MB | Title card → the bay → the line of the switch → before: the state lives on the actor → after: StateHandoff → walkers close (caption: what has to survive) → three seconds of each real-time run, across the cut between them (scaled from 1920×1080 and captioned as such) → the bench card → the ring from above (caption: how it works) → between the walkers → the moon over the sea (caption: the honest limits) → end card with the bench numbers, the CC0 credits and Krish Gangani. 0.8 s cross-fades; CC0 waves and a quiet CC0 music bed |
| `StateHandoff_Gameplay_1080p60.mp4` | 1920×1080, 60 fps, 45.0 s (2,700 frames), AAC 48 kHz, 102.1 MB | Two real-time runs of the packaged Showcase, joined with a plain cut at 22.5 s: without a hand-off, then with StateHandoff. The second run begins at the moment of the schedule at which the first one ends, so the camera and the crowd go on across the cut and only the method changes. The game's own lines show the method, the switches so far and the walkers with a wrong state right now. Waves only |

**Smoothness of the gameplay recording** (measured by `make_videos.py gameplay` with [measure_repeats.py](../Tools/showcase/measure_repeats.py); a frame is a repeat when it differs from the one before by less than 0.1 at 480×270 greyscale; the first and last second, the fades, are left out): **35 repeated frames of 2,579 (1.36 %), longest run 2**. The limits were under 2 % and no run of 3.

## Upload kit (not in git)

In `Portfolio/Fiverr/` and the shared drive folder. Built and checked by [Tools/fiverr_kit.py](../Tools/fiverr_kit.py) from [Tools/showcase/fiverr_kit.json](../Tools/showcase/fiverr_kit.json). `fiverr_kit.py check` prints `KIT OK`.

| File | What it is |
|---|---|
| `01_cover_1024x768.png` | The cover: a 4:3 part of still 01, darkened towards the bottom for the text, with the project name, one line and two bench results |
| `02_before_after_1024x768.png` | The before/after card (annotated 09) |
| `03_switch_1024x768.png` | Still 06, captioned "Full actors inside the ring of light, cheap meshes outside" |
| `04_walkers_1024x768.png` | Still 04, captioned "A lantern is a memory: its colour survives the switch. Art: Poly Haven" |
| `StateHandoff_Fiverr.mp4` | The cinematic at 1920×1080, 30 fps, 66.2 s, H.264, 48.2 MB |
| `StateHandoff_Project_Explained.pdf` | 8 pages in plain English: problem, investigation, solution, tests, measured results with their limits, the Showcase |
| `Fiverr_Portfolio.txt` | Listing title (41 characters) and description (1,081 characters) |
