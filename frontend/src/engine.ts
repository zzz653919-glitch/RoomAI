// Small canvas 3D renderer. One scene, many cameras. Metres; x right, y up, z towards the front.
export type V = [number, number, number]
export type Cam = { name: string; pos: V; target: V; fov: number }
const sub = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
const add = (a: V, b: V): V => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
const mul = (a: V, k: number): V => [a[0] * k, a[1] * k, a[2] * k]
const dot = (a: V, b: V) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const cross = (a: V, b: V): V => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
const norm = (a: V): V => mul(a, 1 / (Math.hypot(...a) || 1))

export function basis(c: Cam, w: number, h: number) {
  const f = norm(sub(c.target, c.pos))
  const up: V = Math.abs(f[1]) > 0.999 ? [0, 0, -1] : [0, 1, 0]
  const r = norm(cross(f, up)), u = cross(r, f)
  const k = (Math.min(h, w * 0.75) / 2) / Math.tan((c.fov * Math.PI) / 360)
  return { f, r, u, k, w, h, pos: c.pos }
}
type B = ReturnType<typeof basis>
const toCam = (b: B, p: V): V => { const d = sub(p, b.pos); return [dot(d, b.r), dot(d, b.u), dot(d, b.f)] }
const screen = (b: B, c: V): [number, number] => [b.w / 2 + (c[0] / c[2]) * b.k, b.h / 2 - (c[1] / c[2]) * b.k]
export function project(b: B, pts: V[]): [number, number][] {
  const cs = pts.map(p => toCam(b, p)), out: V[] = [], near = 0.05
  cs.forEach((a, i) => {
    const n = cs[(i + 1) % cs.length]
    if (a[2] >= near) out.push(a)
    if (a[2] >= near !== n[2] >= near) {
      const t = (near - a[2]) / (n[2] - a[2])
      out.push([a[0] + (n[0] - a[0]) * t, a[1] + (n[1] - a[1]) * t, near])
    }
  })
  return out.map(c => screen(b, c))
}
export function floorHit(c: Cam, w: number, h: number, sx: number, sy: number, y = 0): [number, number] | null {
  const b = basis(c, w, h)
  const d = add(add(b.f, mul(b.r, (sx - w / 2) / b.k)), mul(b.u, (h / 2 - sy) / b.k))
  const t = (y - c.pos[1]) / d[1]
  return Math.abs(d[1]) < 1e-6 || t <= 0 ? null : [c.pos[0] + d[0] * t, c.pos[2] + d[2] * t]
}

// ---- geometry ----
export function corners(it: any, grow = 0): [number, number][] {
  const a = (it.rot * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a), w = it.w / 2 + grow, d = it.d / 2 + grow
  return ([[-w, -d], [w, -d], [w, d], [-w, d]] as const).map(([x, z]) => [it.x + x * c + z * s, it.z - x * s + z * c])
}
export function overlap(p: [number, number][], q: [number, number][]) {
  for (const poly of [p, q]) for (let i = 0; i < poly.length; i++) {
    const [ax, az] = poly[i], [bx, bz] = poly[(i + 1) % poly.length]
    const n = Math.hypot(bx - ax, bz - az) || 1, nx = (az - bz) / n, nz = (bx - ax) / n
    const a = p.map(v => v[0] * nx + v[1] * nz), b = q.map(v => v[0] * nx + v[1] * nz)
    if (Math.max(...a) <= Math.min(...b) + 1e-6 || Math.max(...b) <= Math.min(...a) + 1e-6) return false
  }
  return true
}
/** True when the piece stays inside the walls and intersects no other piece. */
export function fits(scene: any, it: any) {
  const p = corners(it), { width: W, depth: D } = scene.room
  if (p.some(([x, z]) => x < -1e-6 || z < -1e-6 || x > W + 1e-6 || z > D + 1e-6)) return false
  return it.category === 'rug' || !scene.items.some((o: any) => o.id !== it.id && o.category !== 'rug' && overlap(p, corners(o)))
}
export function freeSpot(scene: any, it: any) {
  const { width: W, depth: D } = scene.room
  for (const rot of [0, 90, 180, 270]) for (let z = 0; z <= D; z += 0.15) for (let x = 0; x <= W; x += 0.15) {
    const ew = rot % 180 ? it.d : it.w, ed = rot % 180 ? it.w : it.d
    const t = { ...it, rot, x: +(x + ew / 2).toFixed(2), z: +(z + ed / 2).toFixed(2) }
    if (fits(scene, t)) return t
  }
  return null
}

// ---- furniture as boxes: [x, y, z, w, h, d, colour] in the piece's own frame (front = +z) ----
function parts(it: any): number[][] {
  const { w, d, h } = it, leg = 0.06, P: number[][] = []
  const box = (x: number, y: number, z: number, bw: number, bh: number, bd: number, tone = 0) => P.push([x, y, z, bw, bh, bd, tone])
  const legs = (top: number) => [-1, 1].forEach(i => [-1, 1].forEach(j => box(i * (w / 2 - leg), 0, j * (d / 2 - leg), leg, top, leg, -30)))
  const m = it.model
  if (it.category === 'sofa' || m === 'armchair') {
    const arm = Math.min(0.18, w * 0.18), back = d * 0.26
    box(0, 0, back / 2, w - 2 * arm, h * 0.48, d - back)
    box(0, 0, -d / 2 + back / 2, w - 2 * arm, h, back, -14)
    ;[-1, 1].forEach(i => box(i * (w / 2 - arm / 2), 0, 0, arm, h * 0.7, d, -26))
  } else if (it.category === 'bed') {
    box(0, 0, 0.04, w, h * 0.3, d - 0.08, -40)
    box(0, h * 0.3, 0.06, w - 0.06, h * 0.25, d - 0.16, 22)
    box(0, 0, -d / 2 + 0.04, w, h, 0.08, -40)
    box(0, h * 0.55, -d / 2 + 0.38, w * 0.7, h * 0.12, 0.38, 45)
  } else if (it.category === 'table') {
    box(0, h - 0.06, 0, w, 0.06, d); legs(h - 0.06)
  } else if (it.category === 'chair') {
    box(0, h * 0.45, 0, w, 0.07, d); legs(h * 0.45); box(0, h * 0.53, -d / 2 + 0.04, w, h * 0.47, 0.08, -14)
  } else if (it.category === 'lighting') {
    box(0, 0, 0, w * 0.7, 0.03, d * 0.7); box(0, 0.03, 0, 0.04, h - 0.35, 0.04); box(0, h - 0.32, 0, w, 0.32, d, 120)
  } else if (it.category === 'decor') {
    box(0, 0, 0, w * 0.55, h * 0.3, d * 0.55, -70); box(0, h * 0.3, 0, w, h * 0.7, d)
  } else if (it.category === 'shelf') {
    ;[-1, 1].forEach(i => box(i * (w / 2 - 0.02), 0, 0, 0.04, h, d))
    for (let n = 0; n <= 4; n++) box(0, n * (h - 0.04) / 4, 0, w - 0.08, 0.04, d, -12)
  } else {
    box(0, 0, 0, w, h, d)
    if (it.category !== 'rug') [-1, 1].forEach(i => box(i * Math.min(0.09, w / 6), h * 0.55, d / 2 + 0.008, 0.025, Math.min(0.2, h * 0.2), 0.015, -90))
  }
  return P
}
function tone(hex: string, t: number, light = 1) {
  const n = parseInt(hex.slice(1), 16)
  return 'rgb(' + [n >> 16, (n >> 8) & 255, n & 255].map(v => Math.max(0, Math.min(255, Math.round((v + t) * light)))).join(',') + ')'
}
const FACES: [number[], V][] = [ // corner indices, local normal
  [[4, 5, 6, 7], [0, 1, 0]], [[0, 3, 2, 1], [0, -1, 0]], [[3, 7, 6, 2], [0, 0, 1]],
  [[0, 1, 5, 4], [0, 0, -1]], [[1, 2, 6, 5], [1, 0, 0]], [[0, 4, 7, 3], [-1, 0, 0]]]

function boxes(it: any) {
  const a = (it.rot * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
  const rot = (x: number, z: number): [number, number] => [x * c + z * s, -x * s + z * c]
  return parts(it).map(([x, y, z, w, h, d, t]) => {
    const pts: V[] = []
    for (const yy of [y, y + h]) for (const [dx, dz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const [rx, rz] = rot(x + (dx * w) / 2, z + (dz * d) / 2); pts.push([it.x + rx, yy, it.z + rz])
    }
    const min = [0, 1, 2].map(i => Math.min(...pts.map(p => p[i]))), max = [0, 1, 2].map(i => Math.max(...pts.map(p => p[i])))
    return { id: it.id, color: it.color, t, pts, min, max, flat: it.category === 'rug', rot }
  })
}

const wallPoint = (room: any, wall: string, a: number, y: number): V =>
  wall === 'back' ? [a, y, 0] : wall === 'front' ? [a, y, room.depth] : wall === 'left' ? [0, y, a] : [room.width, y, a]

export type Hit = { id: string; poly: [number, number][] }
export function render(ctx: CanvasRenderingContext2D, w: number, h: number, scene: any, cam: Cam, selected?: string): Hit[] {
  const b = basis(cam, w, h), { width: W, depth: D, height: H } = scene.room, hits: Hit[] = []
  ctx.fillStyle = '#e9e9ec'; ctx.fillRect(0, 0, w, h)
  const fill = (pts: V[], color: string, line = 'rgba(0,0,0,.14)', id?: string) => {
    const s = project(b, pts); if (s.length < 3) return
    ctx.beginPath(); s.forEach((p, i) => (i ? ctx.lineTo(...p) : ctx.moveTo(...p))); ctx.closePath()
    ctx.fillStyle = color; ctx.fill(); ctx.strokeStyle = line; ctx.lineWidth = id && id === selected ? 2 : 1
    if (id && id === selected) ctx.strokeStyle = '#2563eb'
    ctx.stroke(); if (id) hits.push({ id, poly: s })
  }
  const inside = cam.pos[0] > 0 && cam.pos[0] < W && cam.pos[2] > 0 && cam.pos[2] < D && cam.pos[1] < H
  if (cam.pos[1] > 0) fill([[0, 0, 0], [W, 0, 0], [W, 0, D], [0, 0, D]], scene.floor_color)
  if (inside) fill([[0, H, 0], [W, H, 0], [W, H, D], [0, H, D]], '#f8f7f4')
  const walls: [string, number, boolean, number][] = [['back', W, cam.pos[2] > 0, 0.97], ['front', W, cam.pos[2] < D, 0.93],
    ['left', D, cam.pos[0] > 0, 0.9], ['right', D, cam.pos[0] < W, 0.86]]
  for (const [name, len, visible, light] of walls) {
    if (!visible) continue
    const q = (a0: number, a1: number, y0: number, y1: number): V[] =>
      [wallPoint(scene.room, name, a0, y0), wallPoint(scene.room, name, a1, y0), wallPoint(scene.room, name, a1, y1), wallPoint(scene.room, name, a0, y1)]
    fill(q(0, len, 0, H), tone(scene.wall_color, 0, light))
    for (const o of scene.openings.filter((o: any) => o.wall === name)) {
      const a1 = Math.min(len, o.offset + o.width), y0 = o.type === 'door' ? 0 : o.sill
      fill(q(o.offset, a1, y0, Math.min(H, y0 + o.height)), o.type === 'door' ? '#a9754a' : '#b9dcef', '#ffffff')
    }
  }
  const all = scene.items.flatMap(boxes)
  const centre = (o: any): V => [(o.min[0] + o.max[0]) / 2, (o.min[1] + o.max[1]) / 2, (o.min[2] + o.max[2]) / 2]
  const list = all.filter((x: any) => !x.flat).sort((p: any, q: any) => Math.hypot(...sub(centre(q), cam.pos)) - Math.hypot(...sub(centre(p), cam.pos)))
  // painter order: A before B when a separating plane puts the camera on B's side
  const after: number[][] = list.map(() => []), indeg = list.map(() => 0)
  const before = (p: any, q: any) => [0, 1, 2].some(i =>
    (p.max[i] <= q.min[i] + 1e-4 && cam.pos[i] >= q.min[i]) || (q.max[i] <= p.min[i] + 1e-4 && cam.pos[i] <= q.max[i]))
  for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) {
    const ij = before(list[i], list[j]), ji = before(list[j], list[i])
    if (ij && !ji) { after[i].push(j); indeg[j]++ } else if (ji && !ij) { after[j].push(i); indeg[i]++ }
  }
  const done = list.map(() => false), order: any[] = []
  while (order.length < list.length) {
    let n = done.findIndex((d, i) => !d && indeg[i] === 0); if (n < 0) n = done.indexOf(false)
    done[n] = true; order.push(list[n]); after[n].forEach(j => indeg[j]--)
  }
  for (const bx of [...all.filter((x: any) => x.flat), ...order]) {
    for (const [idx, n] of FACES) {
      const [nx, nz] = bx.rot(n[0], n[2]), normal: V = [nx, n[1], nz]
      if (dot(normal, sub(cam.pos, bx.pts[idx[0]])) <= 0) continue
      const light = n[1] > 0 ? 1.07 : 0.82 + 0.14 * Math.abs(dot(normal, norm([0.35, 0, 0.9])))
      fill(idx.map(i => bx.pts[i]), tone(bx.color, bx.t, light), 'rgba(0,0,0,.18)', bx.id)
    }
  }
  return hits
}

// ---- cameras ----
export function presets(room: any): Cam[] {
  const { width: W, depth: D, height: H } = room, R = Math.max(W, D), t: V = [W / 2, 0.9, D / 2]
  const c = (name: string, pos: V, fov = 55, target: V = t): Cam => ({ name, pos, target, fov })
  return [c('front', [W / 2, 1.7, D + R * 1.1]), c('left', [-R * 1.1, 1.7, D / 2]), c('right', [W + R * 1.1, 1.7, D / 2]),
    c('corner', [W + R * 0.55, H + 1, D + R * 0.55]), c('opposite', [-R * 0.55, H + 1, -R * 0.55]),
    c('top', [W / 2, R * 2.1, D / 2 + 0.001], 50, [W / 2, 0, D / 2]), c('perspective', [W * 0.95, H * 1.9, D + R * 0.95]),
    c('walk', [W / 2, 1.6, D * 0.85], 75, [W / 2, 1.3, D * 0.3])]
}
export function itemViews(room: any, it: any): Cam[] {
  const a = (it.rot * Math.PI) / 180, t: V = [it.x, it.h / 2, it.z], dist = Math.max(it.w, it.h, it.d) * 1.5 + 0.8
  const at = (name: string, deg: number, k: number, up: number): Cam => {
    const g = a + (deg * Math.PI) / 180
    return { name, target: t, fov: 50, pos: [it.x + Math.sin(g) * dist * k, it.h / 2 + up, it.z + Math.cos(g) * dist * k] }
  }
  return [at('v_front', 0, 1, 0.5), at('v_side', 90, 1, 0.5), at('v_three', 40, 1.05, 0.9), at('v_detail', 25, 0.55, 0.45)]
}
/** Geometry-based scoring (not AI): how much of the furniture and windows each viewpoint inside the room sees. */
export function bestAngles(scene: any, w = 800, h = 600): (Cam & { score: number })[] {
  const { width: W, depth: D } = scene.room, m = 0.25, out: (Cam & { score: number })[] = []
  const spots = [[m, m], [W - m, m], [m, D - m], [W - m, D - m], [W / 2, D - m], [W / 2, m], [m, D / 2], [W - m, D / 2]]
  const items = scene.items.filter((i: any) => i.category !== 'rug')
  for (const [x, z] of spots) for (const y of [1.45, 2.0]) {
    const cam: Cam = { name: '', pos: [x, y, z], target: [W - x * 0.999, 0.8, D - z * 0.999], fov: 75 }
    const b = basis(cam, w, h)
    const seen = (p: V) => { const c = toCam(b, p); if (c[2] < 0.3) return 0; const [sx, sy] = screen(b, c); return sx >= 0 && sx <= w && sy >= 0 && sy <= h ? 1 : 0 }
    let score = 0, total = 0
    for (const it of items) {
      const pts: V[] = [[it.x, it.h / 2, it.z], ...corners(it).map(([cx, cz]) => [cx, it.h, cz] as V)]
      const near = Math.hypot(it.x - x, it.z - z) < 1 ? 0.3 : 1, weight = 0.3 + it.w * it.d
      score += (weight * near * pts.reduce((s, p) => s + seen(p), 0)) / pts.length; total += weight
    }
    score = total ? score / total : 0
    for (const o of scene.openings) if (o.type === 'window') score += 0.12 * seen(wallPoint(scene.room, o.wall, o.offset + o.width / 2, o.sill + o.height / 2))
    out.push({ ...cam, score })
  }
  out.sort((a, b) => b.score - a.score)
  const picked: typeof out = []
  for (const c of out) if (picked.length < 4 && !picked.some(p => Math.hypot(p.pos[0] - c.pos[0], p.pos[2] - c.pos[2]) < 1)) picked.push({ ...c, name: `#${picked.length + 1}` })
  return picked
}
