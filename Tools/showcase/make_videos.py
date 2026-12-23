"""Assemble the Showcase videos (media only; Pillow + numpy + ffmpeg, no engine).

    python -I make_videos.py cards
        Title card, bench card, end card and the caption overlays (Inter, drawn by Pillow) -> Portfolio/Video/_parts/
    python -I make_videos.py retime
        Portfolio/Video/_capture/take_before_raw.mkv and take_after_raw.mkv (capture_gameplay.py: two runs of the same
        schedule, without a hand-off in one and with StateHandoff in the other; every frame the game presented, with the
        time it reached the desktop) -> take_live_60.mkv: the same frames, in order, at a constant 60 fps, the second run
        after the first with a plain cut, plus take_live_60.json with the frame-pacing numbers of both.
    python -I make_videos.py gameplay
        Portfolio/Video/StateHandoff_Gameplay_1080p60.mp4: the two runs, 1920x1080 at 60 fps, labelled "before"
        and "after"; ambience only. Then counts the repeated frames of the finished file
        (gameplay_repeats.json); it must pass the smoothness rule.
    python -I make_videos.py cinematic
        Portfolio/Video/StateHandoff_Cinematic_1440p.mp4: title, the Movie Render Queue shots (2560x1440, 30 fps), one clip
        of the real-time runs across the cut between them (scaled up from 1920x1080, labelled), the bench card, end card; 0.8 s
        cross-fades; CC0 ambience plus a quiet CC0 music bed.
Both files: H.264 High, yuv420p, +faststart, no metadata (-map_metadata -1, and the muxer's own tags are switched off).
Every number on a card or caption comes from the bench: batch 2026-11-21_103723_s5_sh (B0, B2 and StateHandoff, 4,000 agents,
one run of 30 s each; Explanation/09); none comes from the Showcase.
Adapted from UE5-SquadQuery's Showcase pipeline; the cards, captions and cut are this project's.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)     # python -I leaves the script's folder off the path
import measure_repeats  # noqa: E402  (same folder)
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(ROOT, "Tools", "fonts")
VIDEO = os.path.join(ROOT, "Portfolio", "Video")
PARTS = os.path.join(VIDEO, "_parts")
CAPTURES = os.path.join(VIDEO, "_capture")
GAMEPLAY = os.path.join(VIDEO, "StateHandoff_Gameplay_1080p60.mp4")
TAKE = os.path.join(CAPTURES, "take_live_60.mkv")
# The two raw takes and the seconds dropped from the start of each (Windows Graphics Capture starts with a stall). On a busy
# PC the recorder of the second take started late: its picture at time t is the first take's at t + 22.93 s (measured by
# matching the rocks in both). So the takes cannot be shown side by side from their start. With these trims the second one
# begins at the moment of the schedule at which the first one ends (1.63 + 22.5 = 1.20 + 22.93): the camera and the crowd
# go on across the cut, and only the method changes.
HALVES = ((os.path.join(CAPTURES, "take_before_raw.mkv"), 1.63), (os.path.join(CAPTURES, "take_after_raw.mkv"), 1.20))
TAKE_SECONDS = 45.0    # length of the gameplay video: 22.5 s of each run (a capture is 27 s; the end is spare)
# How a take's frames are placed on the 60 fps time line (placed): each frame goes to the 1/60 s slot of the moment
# it reached the desktop, never before the slot after the previous frame's. The arrival times jitter by a refresh or two
# of the 165 Hz desktop, so a frame is only moved later when it arrived more than JITTER_SLOTS of a slot after its own
# slot: jitter is absorbed, while a frame the game really delivered late leaves its earlier frame on screen longer, as
# it was. The output lasts as long as the take did, within JITTER_SLOTS / 60 s.
JITTER_SLOTS = 0.75
DUPLICATE = 0.02       # a raw frame that differs from the one before by less is the same frame delivered twice
STALL_MS = 80.0        # a frame this long means the game or the capture stalled: record again
LIVE_LEFT = 2290       # the real-time captions start here (3840-wide units): right of the game's own status lines
HUD_LINE = (60, 866, 640, 36)   # x, y, w, h of the status line that names the method, red or blue
RENDERS = os.path.join(ROOT, "StateHandoff", "Saved", "MovieRenders")
AUDIO = os.path.join(ROOT, "StateHandoff", "ArtSource", "url")
WAVES = os.path.join(AUDIO, "vistula_waves", "VistulaShort.mp3")
MUSIC = os.path.join(AUDIO, "moonlit_clouds", "moonlit_clouds.wav")
ACCENT = (132, 196, 255)       # StateHandoff: the cold blue of the ring in the moonlight
BEFORE = (255, 112, 92)        # no hand-off: the red of a wrong state
FADE = 0.8
# Shots that have fewer frames than shots.json plans, on purpose. S05: the renderer lost the GPU after frame 153 of 180
# (DXGI_ERROR_DEVICE_HUNG); the cut uses the first 150.
SHORT = {"S05_state": 154}
ENCODE_TAIL = ["-map_metadata", "-1", "-fflags", "+bitexact", "-movflags", "+faststart"]
# The labels of the take's two parts: (kicker, title, note). The facts are the bench's (one run); the
# numbers on screen are the take's own and illustrative.
LABELS = {
    "before": ("Before  \u00b7  state on the actor", "They forget.",
               "Bench: 978 incidents per 1,000 switches. On-screen values: illustrative."),
    "after": ("After  \u00b7  StateHandoff", "They remember.",
              "Bench: 0 in 29,871, one run. On-screen values: illustrative."),
}
# The cinematic, in order: ("card", file, seconds) | ("shot", name, seconds used, caption or None)
#   | ("live", seconds before the cut between the runs, seconds, caption).
# 75.0 s of parts minus 11 cross-fades of 0.8 s = 66.2 s: inside the brief's 60-68 s.
CUT = [("card", "title.png", 4.5),
       ("shot", "S01_headland", 6.0, None),
       ("shot", "S02_ring", 5.0, "cap_ring.png"),
       ("shot", "S03_before", 7.0, "cap_before.png"),
       ("shot", "S04_after", 7.0, "cap_after.png"),
       ("shot", "S05_state", 5.0, "cap_state.png"),
       ("live", 3.0, 6.0, "cap_live.png"),
       ("card", "bench.png", 8.0),
       ("shot", "S06_map", 7.0, "cap_how.png"),
       ("shot", "S07_among", 6.0, None),
       ("shot", "S08_shore", 6.0, "cap_honest.png"),
       ("card", "end.png", 7.5)]


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def tracked(d, xy, text, f, fill, tr):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + tr


def card(path, lines, w=3840, h=2160):
    """lines: (kind, text) drawn top to bottom, left-aligned at a fixed margin, vertically centred as a block."""
    s = w / 3840
    img = Image.new("RGB", (w, h), (7, 9, 13))
    d = ImageDraw.Draw(img)
    styles = {"kicker": (font("Inter-SemiBold.ttf", int(36 * s)), ACCENT, 8, 90),
              "title": (font("InterDisplay-Light.ttf", int(210 * s)), (255, 255, 255), 0, 290),
              "head": (font("InterDisplay-Light.ttf", int(120 * s)), (255, 255, 255), 0, 190),
              "sub": (font("Inter-Regular.ttf", int(58 * s)), (255, 255, 255, 215), 0, 96),
              "fact": (font("InterDisplay-Light.ttf", int(64 * s)), (235, 235, 235), 0, 92),
              "note": (font("Inter-Regular.ttf", int(36 * s)), (170, 170, 170), 0, 60),
              "gap": (None, None, 0, 60),
              "author": (font("Inter-Medium.ttf", int(32 * s)), (190, 190, 190), 7, 60)}
    total = sum(int(styles[k][3] * s) for k, _ in lines)
    x, y = int(300 * s), (h - total) // 2
    for kind, text in lines:
        f, fill, tr, step = styles[kind]
        if f is not None:
            if kind == "kicker":
                d.rectangle([x, y - int(40 * s), x + int(120 * s), y - int(36 * s)], fill=ACCENT)
            if tr:
                tracked(d, (x, y), text.upper(), f, fill, int(tr * s))
            else:
                d.text((x, y), text, font=f, fill=fill)
        y += int(step * s)
    img.save(path)


def bench_card(path, w=3840, h=2160):
    """The three set-ups of the final batch side by side, and what was not measured."""
    img = Image.new("RGB", (w, h), (7, 9, 13))
    d = ImageDraw.Draw(img)
    x0 = 300
    d.rectangle([x0, 230, x0 + 120, 234], fill=ACCENT)
    tracked(d, (x0, 270), "MEASURED ON THE BENCH  \u00b7  4,000 AGENTS  \u00b7  ONE RUN OF 30 S EACH",
            font("Inter-SemiBold.ttf", 36), ACCENT, 8)
    d.text((x0, 350), "The state survives the switch.", font=font("InterDisplay-Light.ttf", 130), fill=(255, 255, 255))
    cols = (x0, x0 + 1330, x0 + 2020, x0 + 2700)
    head = font("Inter-SemiBold.ttf", 32)
    grey = (170, 170, 170)
    for x, label, colour in zip(cols, ("PER RUN", "NO HAND-OFF (B0)", "MIRROR (B2)", "STATEHANDOFF"), (grey, BEFORE, grey, ACCENT)):
        tracked(d, (x, 640), label, head, colour, 6)
    rows = (("Representation switches", "30,117", "30,115", "29,871"),
            ("State incidents found", "29,454", "59", "0"),
            ("Per 1,000 switches", "978.0", "1.96", "0"),
            ("Frame time p99 after a camera jump", "6.02 ms", "6.02 ms", "6.29 ms"))
    big = font("InterDisplay-Light.ttf", 72)
    for k, row in enumerate(rows):
        y = 760 + k * 170
        d.line([x0, y - 34, w - 300, y - 34], fill=(44, 50, 60), width=2)
        for i, (x, text) in enumerate(zip(cols, row)):
            good = i == 3 and k in (1, 2)
            d.text((x, y + (10 if i == 0 else 0)), text, font=font("InterDisplay-Light.ttf", 58) if i == 0 else big,
                   fill=ACCENT if good else (235, 235, 235) if i != 2 else (170, 170, 170))
    note = font("Inter-Regular.ttf", 34)
    lines = ("Actor pooling on; an independent checker compares every agent's health, cooldowns, AI memory and reservation after every frame.",
             "0 in 29,871 is one run (95 % upper bound: about 0.10 per 1,000); the same run repeated later gave 0 again. Pooling off was not measured for StateHandoff.",
             "Not measured: fault injection, the time per switch, the steady-state cost, memory. The frame times were taken with the checker on: indicative only.",
             "Batch 2026-11-21_103723_s5_sh, UE 5.8.4, packaged Development build.")
    for k, text in enumerate(lines):
        d.text((x0, 1530 + k * 60), text, font=note, fill=(170, 170, 170))
    img.save(path)


def caption(path, kicker, title, note, w=3840, h=2160, dark=False, left=190):
    """Transparent overlay: a caption at the bottom over a soft gradient, starting `left` (in 3840-wide units) from the left
    edge. dark: a stronger gradient, for the real-time clips (their own debug text is bright). With left > 190 the
    gradient also fades out towards the left, so the game's status lines in the bottom-left corner of the real-time picture
    stay as bright as the game drew them."""
    s = w / 3840
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = Image.new("L", (1, h), 0)
    for y in range(int(h * 0.62), h):
        t = max(0.0, (y - h * 0.62) / (h * 0.38))
        grad.putpixel((0, y), int((235 if dark else 185) * t ** (1.1 if dark else 1.5)))
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    alpha = np.asarray(grad.resize((w, h)), dtype=np.float32)
    if left > 190:
        columns = np.arange(w, dtype=np.float32)
        ramp = np.clip((columns - (left - 560) * s) / (600 * s), 0.0, 1.0)
        alpha *= (ramp * ramp * (3 - 2 * ramp))[None, :]            # smoothstep: no visible edge
    shade.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    img = Image.alpha_composite(img, shade)
    d = ImageDraw.Draw(img)
    x, y = int(left * s), h - int(430 * s)
    d.rectangle([x, y, x + int(120 * s), y + int(4 * s)], fill=ACCENT + (255,))
    tracked(d, (x, y + int(48 * s)), kicker.upper(), font("Inter-SemiBold.ttf", int(34 * s)), (255, 255, 255, 220), int(7 * s))
    d.text((x, y + int(110 * s)), title, font=font("InterDisplay-Light.ttf", int(110 * s)), fill=(255, 255, 255, 255))
    d.text((x, y + int(260 * s)), note, font=font("Inter-Regular.ttf", int(36 * s)), fill=(255, 255, 255, 170))
    img.save(path)


def cards():
    os.makedirs(PARTS, exist_ok=True)
    card(os.path.join(PARTS, "title.png"), [
        ("kicker", "Project 09  \u00b7  Unreal Engine 5.8  \u00b7  C++  \u00b7  Mass"), ("title", "StateHandoff"),
        ("sub", "Agents that keep their state when their level of detail changes"), ("gap", ""), ("author", "Krish Gangani")])
    bench_card(os.path.join(PARTS, "bench.png"))
    card(os.path.join(PARTS, "end.png"), [
        ("kicker", "Measured on the bench  \u00b7  4,000 agents  \u00b7  actor pooling on"), ("title", "StateHandoff"),
        ("fact", "0 state incidents in 29,871 switches, in one 30-second run"),
        ("fact", "978 per 1,000 switches when the state stays on the actor"),
        ("fact", "p99 frame time after a camera jump: 6.29 ms instead of 6.02 ms"), ("gap", ""),
        ("note", "0 in one run is not a proof: the 95 % upper bound is about 0.10 per 1,000. Not measured: pooling off, fault injection, time per switch, memory."),
        ("note", "The headland is for show, not a benchmark. There, a script picks who is an actor; the hand-off code is the project's own."),
        ("note", "Art: Poly Haven (CC0)  \u00b7  Music: Tsorthan Grove (CC0)  \u00b7  Waves: RandomMind (CC0)  \u00b7  Mannequins and animations: Epic Games"),
        ("gap", ""), ("author", "Krish Gangani")])
    for name, text in {
        "ring": ("The switch", "Full actors near you. Cheap meshes far away.",
                 "Inside the ring of light every walker is a full, animated actor. Outside it is a low-polygon mesh with a small data record."),
        "before": ("Before  \u00b7  the state lives on the actor", "The lantern goes out at the ring.",
                   "The new actor starts from its defaults, so the walker forgets. Bench: 978 incidents per 1,000 switches."),
        "after": ("After  \u00b7  StateHandoff", "The lantern stays lit.",
                  "Same walkers, same moment. The state moves with the switch. Bench: 0 incidents in 29,871 switches, one run."),
        "state": ("What has to survive", "Memory and health.",
                  "The lantern's colour is the walker's AI memory. The ring at its feet is its health."),
        "how": ("How it works", "One owner at a time.",
                "Right after Mass settles which body an agent has, one processor copies its state: actor to entity, or entity to actor."),
        "honest": ("Honest limits", "One run is not a proof.",
                   "0 in 29,871 leaves an upper bound of about 0.10 per 1,000. Pooling off and fault injection were not measured."),
    }.items():
        caption(os.path.join(PARTS, f"cap_{name}.png"), *text)
    caption(os.path.join(PARTS, "cap_live.png"), "Real time  \u00b7  two runs", "Before and after, live.",
            "1080p capture. On-screen values: illustrative.", dark=True, left=LIVE_LEFT)
    for name, text in LABELS.items():
        caption(os.path.join(PARTS, f"cap_take_{name}_1080.png"), *text, 1920, 1080, dark=True, left=LIVE_LEFT)
    print("cards written to", PARTS)


def find_switch(path):
    """The time in the 60 fps take at which the status line that names the method turns from red to blue."""
    x, y, w, h = HUD_LINE
    data = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"crop={w}:{h}:{x}:{y},format=rgb24", "-f", "rawvideo", "-"],
                          capture_output=True, check=True).stdout
    px = np.frombuffer(data, dtype=np.uint8).reshape(-1, w * h, 3).astype(np.int16)
    lit = px.max(axis=2) > 140
    diff = np.where(lit, px[:, :, 2] - px[:, :, 0], 0).sum(axis=1)      # blue minus red of the letters
    blue = diff > 0
    first = int(np.argmax(blue))
    if not blue.any() or blue[:first].any() or (~blue[first:]).any() or first == 0:
        sys.exit(f"{path}: no single red-to-blue switch found in the status line")
    return first / 60.0


def placed(raw, trim, wanted):
    """Which frames of a raw take are written, and for how many frames of the 60 fps file each one stays.
    A raw take holds every frame the game presented, once, stamped with the time it reached the desktop. The desktop is
    composed at the display's refresh rate, so a frame of the 60 fps game stays up for a whole number of refreshes,
    16.7 ms on average. Sampling that at a fixed 60 Hz clock (ffmpeg's fps filter) repeats one frame and drops another
    every time two of them land in the same 16.7 ms slot, although the game made 60 frames every second. So the frames
    are kept in order and each one goes to the 1/60 s slot of its arrival, never before the slot after the previous
    frame's, with JITTER_SLOTS of tolerance for the desktop's arrival jitter. Nothing is interpolated or dropped; a frame
    the game delivered late leaves the frame before it on screen for longer, as it was (the json lists every frame shown
    for 2 or more slots). A gap of STALL_MS or more stops the script (record again).
    Returns ({packet index: frames on screen}, the pacing numbers)."""
    raw_meta = json.load(open(os.path.splitext(raw)[0] + ".json", encoding="utf-8"))
    pts = sorted(float(x) for x in subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", raw],
        capture_output=True, text=True, check=True).stdout.split())
    diffs, _ = measure_repeats.frame_differences(raw)
    if len(diffs) + 1 != len(pts):
        sys.exit(f"{raw}: {len(pts)} packets but {len(diffs) + 1} decoded frames")
    pts = np.array(pts) - pts[0]
    new = np.concatenate([[True], diffs >= DUPLICATE])
    keep = np.flatnonzero(new & (pts >= trim))
    gaps = np.diff(pts[keep]) * 1000.0                          # how long each kept frame stayed up
    slots = (pts[keep] - pts[keep[0]]) * 60.0                   # each kept frame's arrival, in 1/60 s slots
    pos = np.zeros(len(keep), dtype=int)
    for i in range(1, len(keep)):
        pos[i] = max(pos[i - 1] + 1, int(np.floor(slots[i] - JITTER_SLOTS)))
    hold = np.concatenate([np.diff(pos), [1]])                  # output frames each kept frame stays on screen
    first_out = np.concatenate([[0], np.cumsum(hold)])          # the output frame each kept frame starts at
    if first_out[-1] < wanted:
        sys.exit(f"{raw}: only {first_out[-1]} output frames after the first {trim} s; {wanted} needed")
    used = int(np.searchsorted(first_out, wanted, side="left"))  # kept frames that are written
    keep, gaps, hold = keep[:used], gaps[:used], hold[:used]
    hold[-1] = wanted - first_out[used - 1]

    held = [{"seconds": round(float(first_out[i]) / 60.0, 3), "ms": round(float(gaps[i]), 1), "frames_held": int(hold[i])}
            for i in np.flatnonzero(hold[:-1] >= 2)]
    stalls = [round(float(g), 1) for g in gaps if g >= STALL_MS]
    refreshes = np.rint(gaps * raw_meta["capture_hz"] / 1000.0).astype(int)
    meta = {"source": os.path.basename(raw), "trim_seconds": trim, "frames": wanted, "captured_frames": int(len(pts)),
            "repeated_frames_skipped": int((~new[keep[0]:keep[-1] + 1]).sum()), "game_frames_written": used,
            "real_seconds": round(float(pts[keep[-1]] - pts[keep[0]]) + 1 / 60.0, 3), "capture_hz": raw_meta["capture_hz"],
            "refreshes_on_screen": {str(int(k)): int((refreshes == k).sum()) for k in np.unique(refreshes)},
            "gap_ms_mean_p99_max": [round(float(gaps.mean()), 2), round(float(np.percentile(gaps, 99)), 2),
                                    round(float(gaps.max()), 2)],
            "jitter_slots": JITTER_SLOTS, "output_repeats": int((hold - 1).sum()),
            "output_repeats_percent": round(100.0 * float((hold - 1).sum()) / wanted, 2),
            "longest_hold_frames": int(hold.max()), "held_frames": held}
    print(json.dumps({k: v for k, v in meta.items() if k != "held_frames"}, indent=1), flush=True)
    if stalls:
        sys.exit(f"{raw}: stalled frames: {stalls}: record again")
    if meta["output_repeats_percent"] >= 2.0 or meta["longest_hold_frames"] > 3:
        sys.exit(f"{raw}: the take fails the smoothness rule: record again")
    return {int(k): int(n) for k, n in zip(keep, hold)}, meta


def retime():
    """The two raw takes, each placed on the 60 fps time line (placed), written one after the other with a plain cut."""
    size = 1920 * 1080 * 3 // 2              # one yuv420p frame
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "1920x1080",
                            "-framerate", "60", "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "10",
                            "-pix_fmt", "yuv420p", "-map_metadata", "-1", TAKE], stdin=subprocess.PIPE)
    parts = []
    for raw, trim in HALVES:
        times, meta = placed(raw, trim, int(round(TAKE_SECONDS * 30)))
        parts.append(meta)
        dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", raw, "-an", "-fps_mode", "passthrough", "-pix_fmt", "yuv420p",
                                "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        index = 0
        while True:
            frame = dec.stdout.read(size)
            if len(frame) < size:
                break
            for _ in range(times.get(index, 0)):
                enc.stdin.write(frame)
            index += 1
        if dec.wait() != 0:
            sys.exit(f"ffmpeg could not read {raw}")
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit("ffmpeg failed")
    switch = round(find_switch(TAKE), 3)
    if abs(switch - TAKE_SECONDS / 2) > 0.001:
        sys.exit(f"the status line changes at {switch} s, not at the cut: a take shows the wrong source")
    json.dump({"seconds": TAKE_SECONDS, "switch_seconds": switch, "parts": parts},
              open(os.path.splitext(TAKE)[0] + ".json", "w", encoding="utf-8"), indent=1)
    print("wrote", TAKE, "cut at", switch, "s", flush=True)


def run(cmd):
    print(" ".join(cmd), flush=True)
    subprocess.check_call(cmd)


def repeats(path):
    """Repeated frames of the finished file (the first and last second are left out: the fades). It must keep the
    smoothness rule: under 2 % and no run of 3."""
    diffs, fps = measure_repeats.frame_differences(path)
    repeat = diffs < 0.1
    part = repeat[int(fps):len(repeat) - int(fps)]
    longest = run_length = 0
    for r in part:
        run_length = run_length + 1 if r else 0
        longest = max(longest, run_length)
    out = {"video": os.path.basename(path), "threshold": 0.1, "frames": int(len(part)), "repeated_frames": int(part.sum()),
           "repeated_percent": round(100.0 * float(part.sum()) / max(1, len(part)), 3), "longest_run": longest}
    out["pass"] = out["repeated_percent"] < 2.0 and longest < 3
    return out


def switch_time():
    return json.load(open(os.path.splitext(TAKE)[0] + ".json", encoding="utf-8"))["switch_seconds"]


def gameplay():
    switch, total, f = switch_time(), TAKE_SECONDS, 0.4
    inputs = ["-i", TAKE]
    for name in ("before", "after"):
        inputs.extend(["-loop", "1", "-framerate", "60", "-t", str(total), "-i", os.path.join(PARTS, f"cap_take_{name}_1080.png")])
    inputs.extend(["-stream_loop", "-1", "-i", WAVES])
    chain = [f"[1:v]format=rgba,fade=t=in:st=0.4:d={f}:alpha=1,fade=t=out:st={switch - f:.3f}:d={f}:alpha=1[b]",
             f"[2:v]format=rgba,fade=t=in:st={switch:.3f}:d={f}:alpha=1[a]",
             "[0:v]setsar=1[t];[t][b]overlay=0:0:format=auto[tb];[tb][a]overlay=0:0:format=auto,"
             f"fade=t=in:d=0.5,fade=t=out:st={total - 1:.3f}:d=1,format=yuv420p[vout]",
             f"[3:a]volume=0.35,atrim=0:{total:.3f},"
             f"alimiter=limit=0.9,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[aout]"]
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "60",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, GAMEPLAY])
    result = repeats(GAMEPLAY)
    print(json.dumps(result, indent=1), flush=True)
    json.dump(result, open(os.path.join(CAPTURES, "gameplay_repeats.json"), "w", encoding="utf-8"), indent=1)
    if not result["pass"]:
        sys.exit("the gameplay video fails the smoothness rule")


def numbered(sequence):
    """The frames of a rendered shot as 0000, 0001, ... (hard links). Returns (ffmpeg pattern, frames)."""
    source, links = os.path.join(RENDERS, sequence), os.path.join(PARTS, sequence)
    shutil.rmtree(links, ignore_errors=True)
    os.makedirs(links)
    frames = sorted((f for f in os.listdir(source) if f.endswith(".png")), key=lambda f: int(f.split(".")[-2]))
    shots = json.load(open(os.path.join(HERE, "shots.json"), encoding="utf-8"))["shots"]
    planned = {"SEQ_" + s["name"]: SHORT.get(s["name"], int(round(s["seconds"] * 30))) for s in shots}[sequence]
    if [int(f.split(".")[-2]) for f in frames] != list(range(planned)):
        sys.exit(f"{sequence}: {len(frames)} frames, {planned} without a gap expected: render it again")
    for k, f in enumerate(frames):
        os.link(os.path.join(source, f), os.path.join(links, f"{k:04d}.png"))
    return os.path.join(links, "%04d.png"), len(frames)


def cinematic():
    norm = "fps=30,scale=2560:1440:flags=lanczos,format=yuv420p,setsar=1,settb=AVTB"
    inputs, chains, durations, labels = [], [], [], []
    idx = 0
    for k, item in enumerate(CUT):
        kind, seconds = item[0], item[2]
        if kind == "card":
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, item[1])])
            cap = None
        elif kind == "shot":
            pattern, count = numbered("SEQ_" + item[1])
            if count < seconds * 30:
                sys.exit(f"SEQ_{item[1]}: {count} frames, {seconds * 30:.0f} needed")
            inputs.extend(["-framerate", "30", "-t", str(seconds), "-i", pattern])
            cap = item[3]
        else:
            inputs.extend(["-ss", f"{switch_time() - item[1]:.3f}", "-t", str(seconds), "-i", TAKE])
            cap = item[3]
        if cap:
            inputs.extend(["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", os.path.join(PARTS, cap)])
            chains.append(f"[{idx}:v]{norm}[c{k}];[{idx + 1}:v]format=rgba,scale=2560:1440,fade=t=in:st=0.6:d=0.6:alpha=1,"
                          f"fade=t=out:st={seconds - 1.2:.2f}:d=0.6:alpha=1[o{k}];"
                          f"[c{k}][o{k}]overlay=0:0:format=auto,format=yuv420p,settb=AVTB[v{k}]")
            idx += 2
        else:
            chains.append(f"[{idx}:v]{norm}[v{k}]")
            idx += 1
        durations.append(seconds)
        labels.append(f"v{k}")
    prev, offset = labels[0], 0.0
    for k in range(1, len(labels)):
        offset += durations[k - 1] - FADE
        chains.append(f"[{prev}][{labels[k]}]xfade=transition=fade:duration={FADE}:offset={offset:.3f}[x{k}]")
        prev = f"x{k}"
    total = sum(durations) - FADE * (len(durations) - 1)
    chains.append(f"[{prev}]fade=t=in:d=1.0,fade=t=out:st={total - 1.5:.3f}:d=1.5[vout]")
    a, m = idx, idx + 1
    inputs.extend(["-stream_loop", "-1", "-i", WAVES, "-i", MUSIC])
    chains.append(f"[{a}:a]atrim=0:{total:.3f},volume=0.12,afade=t=in:d=2,afade=t=out:st={total - 3:.3f}:d=3[wav];"
                  f"[{m}:a]atrim=0:{total:.3f},volume=1.6,afade=t=in:d=3,afade=t=out:st={total - 4:.3f}:d=4[mus];"
                  f"[wav][mus]amix=inputs=2:normalize=0,alimiter=limit=0.9[aout]")
    out = os.path.join(VIDEO, "StateHandoff_Cinematic_1440p.mp4")
    print(f"cinematic: {total:.2f} s", flush=True)
    if not 60.0 <= total <= 68.0:
        sys.exit(f"cinematic: {total:.2f} s is outside the brief's 60-68 s; change CUT")
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-t", f"{total:.3f}", *ENCODE_TAIL, out])


if __name__ == "__main__":
    {"cards": cards, "retime": retime, "gameplay": gameplay, "cinematic": cinematic}.get(sys.argv[1] if len(sys.argv) > 1 else "",
                                                                             lambda: sys.exit(__doc__))()
