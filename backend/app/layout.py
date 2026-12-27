"""Furniture placement engine. Coordinates are metres: origin at the back-left floor
corner, x to the right (width), z towards the front (depth). rot=0 faces +z."""
import math, random
from collections import deque

WALL_HUGGERS = {"sofa", "bed", "wardrobe", "cabinet", "shelf", "kitchen"}
FLAT = {"rug"}
CLEAR = 0.04          # minimum gap between pieces
AGENT = 0.28          # half width of a walking person
STEP = 0.1

def corners(x, z, w, d, rot):
    a = math.radians(rot); c, s = math.cos(a), math.sin(a)
    return [(x + px * c + pz * s, z - px * s + pz * c)
            for px, pz in ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2))]

def overlap(p, r, gap=0.0):
    """Separating axis test for two convex polygons."""
    for poly in (p, r):
        for i in range(len(poly)):
            ax, az = poly[i]; bx, bz = poly[(i + 1) % len(poly)]
            nx, nz = az - bz, bx - ax
            n = math.hypot(nx, nz) or 1
            nx, nz = nx / n, nz / n
            a = [x * nx + z * nz for x, z in p]; b = [x * nx + z * nz for x, z in r]
            if max(a) + gap <= min(b) + 1e-9 or max(b) + gap <= min(a) + 1e-9:
                return False
    return True

def poly(it):
    return corners(it["x"], it["z"], it["w"], it["d"], it["rot"])

def wall_rect(room, o, depth):
    """Rectangle of floor in front of an opening."""
    W, D = room["width"], room["depth"]
    a, b = o["offset"], o["offset"] + o["width"]
    x0, x1, z0, z1 = {"back": (a, b, 0, depth), "front": (a, b, D - depth, D),
                      "left": (0, depth, a, b), "right": (W - depth, W, a, b)}[o["wall"]]
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]

def problems(scene, it, others) -> list[str]:
    room = scene["room"]; p = poly(it); out = []
    if any(x < -1e-6 or z < -1e-6 or x > room["width"] + 1e-6 or z > room["depth"] + 1e-6 for x, z in p):
        out.append("outside_room")
    if it["h"] > room["height"] + 1e-6:
        out.append("too_tall")
    if it["category"] in FLAT:
        return out
    if any(o["category"] not in FLAT and o["id"] != it["id"] and overlap(p, poly(o)) for o in others):
        out.append("collision")
    for o in scene["openings"]:
        if o["type"] == "door" and overlap(p, wall_rect(room, o, min(o["width"], 1.0))):
            out.append("blocks_door")
        if o["type"] == "window" and it["h"] > o["sill"] + 0.15 and overlap(p, wall_rect(room, o, 0.35)):
            out.append("blocks_window")
    return sorted(set(out))

def unreachable(scene, items) -> list[str]:
    """Ids of pieces a person cannot walk up to from a door (or from the room centre)."""
    room = scene["room"]; step = 0.15
    nx, nz = int(room["width"] / step), int(room["depth"] / step)
    solid = [(i, poly(i)) for i in items if i["category"] not in FLAT]
    def free(i, j):
        x, z = (i + .5) * step, (j + .5) * step
        if x < AGENT or z < AGENT or x > room["width"] - AGENT or z > room["depth"] - AGENT:
            return False
        sq = [(x-AGENT, z-AGENT), (x+AGENT, z-AGENT), (x+AGENT, z+AGENT), (x-AGENT, z+AGENT)]
        return not any(overlap(sq, p) for _, p in solid)
    grid = {(i, j) for i in range(nx) for j in range(nz) if free(i, j)}
    if not grid:
        return [i for i, _ in solid]
    doors = [o for o in scene["openings"] if o["type"] == "door"]
    if doors:
        r = wall_rect(room, doors[0], 0.6)
        sx, sz = sum(x for x, _ in r) / 4, sum(z for _, z in r) / 4
    else:
        sx, sz = room["width"] / 2, room["depth"] / 2
    start = min(grid, key=lambda c: ((c[0]+.5)*step - sx)**2 + ((c[1]+.5)*step - sz)**2)
    seen = {start}; todo = deque([start])
    while todo:
        i, j = todo.popleft()
        for n in ((i+1, j), (i-1, j), (i, j+1), (i, j-1)):
            if n in grid and n not in seen:
                seen.add(n); todo.append(n)
    bad = []
    for it in items:
        if it["category"] in FLAT | {"decor", "lighting"}:
            continue
        grown = corners(it["x"], it["z"], it["w"] + 1.0, it["d"] + 1.0, it["rot"])
        if not any(overlap(grown, [((i+.5)*step-.01, (j+.5)*step-.01), ((i+.5)*step+.01, (j+.5)*step-.01),
                                   ((i+.5)*step+.01, (j+.5)*step+.01)]) for i, j in seen):
            bad.append(it["id"])
    return bad

def validate(scene) -> dict[str, list[str]]:
    items = scene["items"]; out = {}
    for it in items:
        p = problems(scene, it, items)
        if p: out[it["id"]] = p
    for i in unreachable(scene, items):
        out.setdefault(i, []).append("unreachable")
    return out

def _frange(a, b):
    n = max(0, int((b - a) / STEP + 1e-6))
    return [a + k * STEP for k in range(n + 1)] + ([b] if b - a > n * STEP + 1e-3 else [])

def candidates(room, it):
    W, D, w, d = room["width"], room["depth"], it["w"], it["d"]
    out = []
    if w <= W and d <= D:
        xs = _frange(w/2, W - w/2)
        out += [(x, d/2, 0, "back") for x in xs] + [(x, D - d/2, 180, "front") for x in xs]
    if d <= W and w <= D:
        zs = _frange(w/2, D - w/2)
        out += [(d/2, z, 90, "left") for z in zs] + [(W - d/2, z, 270, "right") for z in zs]
    if it["category"] not in WALL_HUGGERS:
        for rot in (0, 90, 180, 270):
            ew, ed = (w, d) if rot % 180 == 0 else (d, w)
            if ew <= W and ed <= D:
                out += [(x, z, rot, None) for x in _frange(ew/2, W-ew/2)[::2] for z in _frange(ed/2, D-ed/2)[::2]]
    return out

def forward(rot):
    a = math.radians(rot)
    return math.sin(a), math.cos(a)

def score(scene, it, pos, placed, prefer, rng):
    x, z, rot, wall = pos
    room = scene["room"]; W, D = room["width"], room["depth"]; cat = it["category"]
    s = rng.random() * 0.15
    by = lambda c: [p for p in placed if p["category"] == c]
    windows = [o for o in scene["openings"] if o["type"] == "window"]
    def centre(o):
        r = wall_rect(room, o, 0.1)
        return sum(a for a, _ in r)/4, sum(b for _, b in r)/4
    along = {"back": W, "front": W, "left": D, "right": D}
    if cat in WALL_HUGGERS and wall:
        coord = x if wall in ("back", "front") else z
        centred = 1 - abs(coord - along[wall]/2) / (along[wall]/2)
        if cat in ("sofa", "bed"):
            s += 3 * centred + (4 if wall == prefer else 0)
        else:
            s += 2.5 * (1 - centred)          # storage goes towards corners
    anchor = by("sofa") or by("bed")
    low = it["h"] <= 0.55
    if anchor:
        a = anchor[0]; fx, fz = forward(a["rot"])
        rx, rz = x - a["x"], z - a["z"]
        front, side = rx*fx + rz*fz, abs(rx*fz - rz*fx)
        if cat == "table" and low and a["category"] == "sofa":
            want = a["d"]/2 + 0.4 + it["d"]/2
            s += 8 - 6*abs(front - want) - 4*side - (abs(rot - a["rot"]) % 180)/90
        if cat in ("table", "cabinet") and low and a["category"] == "bed":
            s += 7 - 8*abs(side - (a["w"]/2 + it["w"]/2 + 0.08)) - 5*abs(front + a["d"]/2 - it["d"]/2)
        if cat == "rug":
            s += 8 - 5*math.hypot(front - a["d"]/2 - 0.1, side)
        if cat == "cabinet" and "tv" in it["model"] and a["category"] == "sofa":
            toward = -(math.sin(math.radians(rot))*fx + math.cos(math.radians(rot))*fz)
            s += 5*toward - 3*side + min(front, 3.5)
    tables = [t for t in by("table") if t["h"] > 0.55]
    if cat == "chair" and tables:
        t = min(tables, key=lambda t: sum(1 for c in by("chair") if math.hypot(c["x"]-t["x"], c["z"]-t["z"]) < 1.2))
        dx, dz = t["x"] - x, t["z"] - z; dist = math.hypot(dx, dz) or 1
        fx, fz = forward(rot)
        s += 9 - 8*abs(dist - (min(t["w"], t["d"])/2 + it["d"]/2 + 0.1)) + 3*(fx*dx + fz*dz)/dist
    if windows and cat in ("table", "chair") and it["h"] > 0.55:
        s += max(0, 3 - min(math.hypot(x - cx, z - cz) for cx, cz in map(centre, windows)))
    if cat == "table" and not low and wall is None:
        s += 1.5 - 0.5*math.hypot(x - W/2, z - D/2)
    if cat in ("lighting", "decor"):
        s += -min(math.hypot(x - a, z - b) for a in (0, W) for b in (0, D))
    if cat == "rug" and not anchor:
        s += 3 - math.hypot(x - W/2, z - D/2)
    return s

def arrange(scene, prefer="back", seed=0) -> dict:
    """One arrangement. Pieces that cannot be placed validly stay put and are reported."""
    rng = random.Random(seed)
    rank = {"bed": 0, "sofa": 0, "kitchen": 1, "wardrobe": 2, "table": 4, "cabinet": 3, "shelf": 3,
            "chair": 5, "lighting": 6, "decor": 7, "rug": 8}
    order = sorted(scene["items"], key=lambda i: (rank[i["category"]], -i["w"]*i["d"]))
    placed, unplaced = [], []
    for it in order:
        scored = sorted(((score(scene, it, p, placed, prefer, rng), p) for p in candidates(scene["room"], it)),
                        key=lambda t: -t[0])
        best = None
        for _, (x, z, rot, _w) in scored:
            trial = {**it, "x": round(x, 3), "z": round(z, 3), "rot": rot}
            grown = {**trial, "w": trial["w"] + 2*CLEAR, "d": trial["d"] + 2*CLEAR}
            if problems(scene, trial, placed):
                continue
            if it["category"] not in FLAT and any(o["category"] not in FLAT and overlap(poly(grown), poly(o))
                    and not _touch_ok(it, o) for o in placed):
                continue
            if it["category"] not in FLAT and unreachable(scene, placed + [trial]):
                continue
            best = trial; break
        if best is None:
            unplaced.append(it["id"]); best = dict(it)
        placed.append(best)
    by_id = {p["id"]: p for p in placed}
    items = [by_id[i["id"]] for i in scene["items"]]
    result = {**scene, "items": items}
    return {"scene": result, "unplaced": unplaced, "issues": validate(result)}

def _touch_ok(a, b):
    return {a["category"], b["category"]} in ({"chair", "table"}, {"bed", "table"}, {"bed", "cabinet"})

def arrangements(scene, count=3) -> list[dict]:
    out, seen = [], set()
    for n, wall in enumerate(["back", "left", "right", "front"]):
        r = arrange(scene, wall, seed=n)
        key = tuple((round(i["x"], 1), round(i["z"], 1), i["rot"]) for i in r["scene"]["items"])
        if key not in seen:
            seen.add(key); r["anchor_wall"] = wall; out.append(r)
    out.sort(key=lambda r: (len(r["unplaced"]), len(r["issues"])))
    return out[:count]
