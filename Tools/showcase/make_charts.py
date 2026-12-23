"""Draw the result charts and the architecture picture for the README and the portfolio folder.

    python -I Tools\\showcase\\make_charts.py

Reads the committed batch summaries (Benchmarks\\Summaries, written by Tools\\csv_stats.py); no result is typed here. Writes
  Media\\incidents_per_1000.png   state incidents per 1,000 representation switches, every configuration
  Media\\flip_p99_frame_ms.png    p99 frame time in the 60 frames after a camera jump, both runs of the final batch
  Media\\architecture.png         who owns the state at a switch, without and with StateHandoff
plus the same pictures as Portfolio\\02_result_incidents.png, 03_result_flip_frames.png and 04_architecture.png.
Adapted from UE5-SquadQuery's Showcase pipeline.
"""
import os
import shutil

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FONTS = os.path.join(HERE, "..", "fonts")
SUMMARIES = os.path.join(ROOT, "Benchmarks", "Summaries")
FINAL, REPEAT = "2026-11-21_103723_s5_sh", "2026-12-21_131617_s5_sh"
W, H, M = 2400, 1350, 120
SURFACE, INK, SOFT, FAINT, GRID = "#0E1116", "#F2F4F7", "#B4BBC6", "#8A93A1", "#262C36"
OLD, BASE, NEW = "#E0604E", "#7C8798", "#4F9BE0"        # no hand-off: red; the other baselines: grey; StateHandoff: blue
SETUP = "4,000 agents, checker on, one 30 s run per bar, UE 5.8.4, packaged Development"


def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name + ".ttf"), size)


TITLE, SUB = font("InterDisplay-Light", 72), font("Inter-Regular", 34)
HEAD, LABEL, VALUE, NOTE = font("Inter-SemiBold", 36), font("Inter-Regular", 32), font("Inter-SemiBold", 34), font("Inter-Regular", 28)


def paragraph(d, x, y, text, f, fill, width, step):
    line = ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if d.textlength(trial, font=f) > width:
            d.text((x, y), line, font=f, fill=fill)
            y, trial = y + step, word
        line = trial
    d.text((x, y), line, font=f, fill=fill)
    return y + step


def canvas(title, sub, footer):
    img = Image.new("RGB", (W, H), SURFACE)
    d = ImageDraw.Draw(img)
    d.text((M, 84), title, font=TITLE, fill=INK)
    paragraph(d, M, 186, sub, SUB, SOFT, W - 2 * M, 46)
    d.text((M, H - 76), footer, font=NOTE, fill=FAINT)
    d.text((W - M - d.textlength("Krish Gangani", font=NOTE), H - 76), "Krish Gangani", font=NOTE, fill=FAINT)
    return img, d


def table(batch):
    """{config: {column: first number}} from a batch summary: a cell is "a [min-max] / b [min-max] ...", one run each."""
    out, head = {}, None
    for line in open(os.path.join(SUMMARIES, f"{batch}_summary.md"), encoding="utf-8"):
        if not line.startswith("|"):
            head = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if head is None:
            head = cells
        elif not cells[0].startswith("---"):
            out[cells[0]] = {key: float(cell.split()[0]) for key, cell in zip(head[2:], cells[2:])}
    return out


def bars(d, y, rows, text, top, step=92, x0=1010, limit=None):
    """rows: (label, value, colour). One scale from zero."""
    x1 = W - M - 420
    for k, (label, value, colour) in enumerate(rows):
        yy = y + k * step
        d.text((x0 - 28 - d.textlength(label, font=LABEL), yy + 8), label, font=LABEL, fill=INK if colour != BASE else SOFT)
        w = (x1 - x0) * value / top
        if w >= 1:
            d.rounded_rectangle((x0, yy, x0 + max(w, 5), yy + 56), 6, fill=colour)
        d.text((x0 + w + 20, yy + 7), text(value), font=VALUE, fill=INK)
    d.line((x0, y - 12, x0, y + len(rows) * step - 24), fill=FAINT, width=3)
    return lambda v: x0 + (x1 - x0) * v / top


def incidents():
    img, d = canvas("What happens to an agent's state when its body is switched",
                    "State incidents per 1,000 representation switches. An independent checker compares health, cooldowns, AI memory and "
                    "the reservation of every agent with a reference model after every frame.", SETUP)
    final, on, off, entity = table(FINAL), table("2026-11-21_084721_s3a_p1"), table("2026-11-21_084626_s3a_p0"), table("2026-11-21_084606_s3a_b3p1")
    column = "Incidents per 1,000"
    rows = [("No hand-off (B0), pooling on", final["B0"][column], OLD), ("No hand-off (B0), pooling off", off["B0"][column], OLD),
            ("Lifecycle pattern (B1), pooling off", off["B1"][column], BASE), ("Lifecycle pattern (B1), pooling on", on["B1"][column], BASE),
            ("Mirror every frame (B2), pooling on", final["B2"][column], BASE), ("Entity owns all (B3), pooling on", entity["B3"][column], BASE),
            ("StateHandoff, pooling on", final["SH"][column], NEW)]
    bars(d, 330, rows, lambda v: "0" if v == 0 else f"{v:.2f}" if v < 10 else f"{v:.1f}", 1000.0)
    n = int(final["SH"]["Transitions per run"])
    paragraph(d, M, 1010, f"StateHandoff: 0 incidents in {n:,} switches, and 0 again when the run was repeated with the same settings and seed. One run with 0 "
              f"still allows about {3000 / n:.2f} per 1,000 (95 % upper bound). With pooling off StateHandoff was not measured. The lifecycle pattern (B1) is "
              "also clean while pooling is on. Fault injection was not built.", NOTE, SOFT, W - 2 * M, 42)
    assert table(REPEAT)["SH"][column] == 0.0
    return img


def flip_frames():
    img, d = canvas("The frames after a camera jump",
                    "p99 frame time, milliseconds, in the 60 frames after every jump, when hundreds of agents switch at once. The same three set-ups, "
                    "run twice, a month apart.", SETUP)
    column = "Flip windows: FrameTime p99 / max (ms)"
    first, again = table(FINAL), table(REPEAT)
    top = max(t[c][column] for t in (first, again) for c in ("B0", "B2", "SH"))
    for y, title, t in ((400, "2026-11-21 (the result)", first), (760, "2026-12-21 (repeat)", again)):
        d.text((M, y - 62), title, font=HEAD, fill=INK)
        bars(d, y, [("No hand-off (B0)", t["B0"][column], OLD), ("Mirror every frame (B2)", t["B2"][column], BASE), ("StateHandoff", t["SH"][column], NEW)],
             lambda v: f"{v:.2f} ms", top, step=84)
    difference = first["SH"][column] - first["B0"][column]
    paragraph(d, M, 1070, f"In the first batch StateHandoff is {difference:.2f} ms above B0, inside the target of 0.5 ms. In the repeat B0 ran first, without a warm-up "
              f"run, so compare with B2 there: {again['SH'][column] - again['B2'][column]:.2f} ms more. Single runs with the checker on: read this as indicative. The time per switch, the steady-state cost and memory were not measured.",
              NOTE, SOFT, W - 2 * M, 42)
    return img


def box(d, rect, head, lines, edge=GRID):
    d.rounded_rectangle(rect, 18, fill="#151A21", outline=edge, width=3)
    x, y = rect[0] + 32, rect[1] + 26
    d.text((x, y), head, font=HEAD, fill=INK)
    y += 60
    for line in lines:
        y = paragraph(d, x, y, line, NOTE, SOFT, rect[2] - rect[0] - 64, 38) + 6
    assert y <= rect[3], f"text runs out of the box '{head}'"


def arrow(d, a, b, colour=FAINT):
    d.line((*a, *b), fill=colour, width=4)
    s = 1 if b[0] > a[0] else -1
    d.polygon([(b[0] + 4 * s, b[1]), (b[0] - 18 * s, b[1] - 12), (b[0] - 18 * s, b[1] + 12)], fill=colour)


def architecture():
    img, d = canvas("An agent gets a new body: who owns its state?",
                    "Near the camera an agent is a full actor, far away a mesh instance. Mass carries only its movement across.",
                    "Blue: the plugin StateHandoffCore. Not built: capture on a template swap or a destroyed actor, fault injection, the debug view.")
    d.text((M, 300), "WITHOUT A HAND-OFF (B0)", font=HEAD, fill=OLD)
    box(d, (M, 360, 780, 640), "State lives on the actor", ["Health, cooldowns, AI memory and the reservation sit in actor components."], OLD)
    box(d, (900, 360, 1560, 640), "Mass takes the actor away", ["The agent becomes a mesh instance. Nothing copies its state back."], OLD)
    box(d, (1680, 360, W - M, 640), "The next actor is blank", ["It starts with default values, or with those of the agent that had it before."], OLD)
    d.text((M, 710), "WITH STATEHANDOFF", font=HEAD, fill=NEW)
    box(d, (M, 770, 780, 1130), "One owner per field", ["The actor owns the state while the agent has an active one, the entity otherwise.",
                                                        "Registered channels say which component and fragment hold the same struct."], NEW)
    box(d, (900, 770, 1560, 1130), "USHHandoffProcessor", ["Runs right after Mass has settled the representation.",
                                                           "Actor gone: capture into the entity. New actor: restore from the entity."], NEW)
    box(d, (1680, 770, W - M, 1130), "USHStateHandoffSubsystem", ["Copies each channel by reflection.", "The checker compares the result with a reference model "
                                                                  "that saw the same events."], NEW)
    for y, colour in ((500, OLD), (950, NEW)):
        arrow(d, (780, y), (896, y), colour)
        arrow(d, (1560, y), (1676, y), colour)
    return img


def main():
    portfolio = os.path.join(ROOT, "Portfolio")
    os.makedirs(portfolio, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "Media"), exist_ok=True)
    for img, name, copy in ((incidents(), "incidents_per_1000.png", "02_result_incidents.png"),
                            (flip_frames(), "flip_p99_frame_ms.png", "03_result_flip_frames.png"),
                            (architecture(), "architecture.png", "04_architecture.png")):
        path = os.path.join(ROOT, "Media", name)
        img.save(path, optimize=True)
        shutil.copyfile(path, os.path.join(portfolio, copy))
        print("wrote", path)


if __name__ == "__main__":
    main()
