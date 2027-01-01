"""The picture library: made once, reused by every format. python -m creative.pictures microwave_closed"""
import sys
import yaml
from .common import HERE, load, now, save
from .providers import use

LIB = HERE / "assets" / "pictures"
BOOK = yaml.safe_load((HERE / "pictures.yaml").read_text())


def path(name): return LIB / f"{name}.png"
def info(name): return load(LIB / "made.json", {}).get(name)


def make(name, again=False):
    """Draws one picture unless it is there already. The cost is written down beside it."""
    if path(name).exists() and not again: return info(name)
    b = BOOK["pictures"][name]
    got = use("picture")(b["prompt"].strip() + "\n\nStyle: " + BOOK["style"], b["size"], path(name), [path(r) for r in b.get("refs", [])])
    made = load(LIB / "made.json", {})
    made[name] = got | dict(at=now(), size=b["size"])
    save(LIB / "made.json", made)
    return made[name]


def cut(name, names, min_share=0.004):
    """Cuts a sheet of separate objects into single pictures, in reading order (top row first)."""
    import numpy as np
    from PIL import Image
    im = Image.open(path(name)).convert("RGBA"); a = np.array(im)[..., 3] > 40
    h, w = a.shape; step = 4; small = a[::step, ::step]; seen = np.zeros(small.shape, bool); boxes = []
    for y, x in zip(*np.nonzero(small)):
        if seen[y, x]: continue
        stack, ys, xs = [(y, x)], [], []; seen[y, x] = True
        while stack:
            cy, cx = stack.pop(); ys.append(cy); xs.append(cx)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < small.shape[0] and 0 <= nx < small.shape[1] and small[ny, nx] and not seen[ny, nx]: seen[ny, nx] = True; stack.append((ny, nx))
        if len(ys) > small.size * min_share: boxes.append((min(xs) * step, min(ys) * step, (max(xs) + 1) * step, (max(ys) + 1) * step))
    boxes.sort(key=lambda b: ((b[1] + b[3]) / 2 > h / 2, b[0]))
    if len(boxes) != len(names): raise RuntimeError(f"{name}: found {len(boxes)} objects, expected {len(names)}")
    for n, (l, t, r, b) in zip(names, boxes): im.crop((max(0, l - 6), max(0, t - 6), min(w, r + 6), min(h, b + 6))).save(LIB / f"{n}.png")
    return boxes


if __name__ == "__main__":
    for n in sys.argv[1:]: print(n, make(n), flush=True)
