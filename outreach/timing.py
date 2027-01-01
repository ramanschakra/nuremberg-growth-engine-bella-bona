"""How long the prospect waits for each answer, worked out from times the call page saves.
python -m outreach.timing CALL_ID"""
import json, statistics, sys
from . import calls
from .common import load

PARTS = ["noticing the end of speech", "extra rounds for notes and rules", "model until first sound", "playback"]


def turns(marks):
    """marks: [ms, what, detail]. One entry per answer: the silence between the prospect's last sound and the AI's first one, and its parts."""
    marks = sorted(marks, key=lambda m: m[0]); out, last = [], 0
    at = lambda what, a, b: [m[0] for m in marks if m[1] == what and a <= m[0] <= b]
    for start in at("output_audio_buffer.started", 0, float("inf")):
        spoke = [m[0] for m in marks if m[1] == "mic off" and last < m[0] <= start]
        heard = at("ai on", start - 60, start + 3000)
        noticed = [t for t in at("input_audio_buffer.speech_stopped", spoke[-1] - 400, start)] if spoke else []
        if spoke and heard and noticed:
            end, noticed, answers = spoke[-1], noticed[-1], at("response.created", noticed[-1] - 20, start)
            if answers: out.append(dict(at=end, silence=heard[0] - end, parts=dict(zip(PARTS, (noticed - end, answers[-1] - noticed, start - answers[-1], heard[0] - start)))))
        last = start
    return out


def cut_offs(marks):
    """How often the AI was already speaking when the prospect went on within a second and a half, so it may have cut in."""
    marks = sorted(marks, key=lambda m: m[0]); offs = [m[0] for m in marks if m[1] == "mic off"]
    return sum(1 for a in (m[0] for m in marks if m[1] == "ai on") for on in (m[0] for m in marks if m[1] == "mic on") if 0 < on - a < 1500 and any(0 < a - o < 1500 for o in offs))


def report(marks):
    t = turns(marks)
    if not t: return dict(answers=0)
    mid = lambda xs: round(statistics.median(xs) / 1000, 2)
    return dict(answers=len(t), median=mid([x["silence"] for x in t]), worst=round(max(x["silence"] for x in t) / 1000, 2), parts_median={p: mid([x["parts"][p] for x in t]) for p in PARTS}, may_have_cut_in=cut_offs(marks), each=[round(x["silence"] / 1000, 2) for x in t])


if __name__ == "__main__": print(json.dumps(report(load(calls.FOLDER / sys.argv[1] / "timing.json")["marks"]), indent=1))
