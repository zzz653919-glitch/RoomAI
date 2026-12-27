import React, { useEffect, useRef, useState } from 'react'
import * as E from './engine'
import { useApp, api, download, sceneImage, Num, Preview } from './base'

const uid = () => Math.random().toString(36).slice(2, 12)
const LABEL: any = { front: 'front_view', left: 'left_view', right: 'right_view' }

export default function Editor({ project, scene, change, undo, redo }: any) {
  const { t, cfg } = useApp()
  const ref = useRef<HTMLCanvasElement>(null), hits = useRef<E.Hit[]>([]), drag = useRef<any>(null)
  const [size, setSize] = useState([800, 600])
  const [cam, setCam] = useState<E.Cam>(() => E.presets(scene.room).find(c => c.name === 'perspective')!)
  const [sel, setSel] = useState<string>(), [live, setLive] = useState<any>(null), [msg, setMsg] = useState('')
  const [best, setBest] = useState<E.Cam[]>([]), [options, setOptions] = useState<any[]>([])
  const view = live || scene, item = view.items.find((i: any) => i.id === sel), walking = cam.name === 'walk'

  useEffect(() => { const el = ref.current!.parentElement!; const ro = new ResizeObserver(() => setSize([el.clientWidth, Math.round(Math.min(el.clientWidth * 0.75, window.innerHeight * 0.72))])); ro.observe(el); return () => ro.disconnect() }, [])
  useEffect(() => {
    const c = ref.current!, dpr = window.devicePixelRatio || 1; c.width = size[0] * dpr; c.height = size[1] * dpr
    const g = c.getContext('2d')!; g.scale(dpr, dpr); hits.current = E.render(g, size[0], size[1], view, cam, sel)
  }, [view, cam, sel, size])

  const orbit = (dx: number, dy: number, zoom = 1) => setCam(c => {
    if (c.name === 'walk') {
      const d = [0, 1, 2].map(i => c.target[i] - c.pos[i]); let yaw = Math.atan2(d[0], d[2]) - dx * 0.005
      const pitch = Math.max(-1.2, Math.min(1.2, Math.atan2(d[1], Math.hypot(d[0], d[2])) + dy * 0.005))
      return { ...c, target: [c.pos[0] + Math.sin(yaw) * Math.cos(pitch), c.pos[1] + Math.sin(pitch), c.pos[2] + Math.cos(yaw) * Math.cos(pitch)], fov: Math.max(40, Math.min(95, c.fov * zoom)) }
    }
    const d = [0, 1, 2].map(i => c.pos[i] - c.target[i]), r = Math.max(0.8, Math.min(40, Math.hypot(...d) * zoom))
    const yaw = Math.atan2(d[0], d[2]) - dx * 0.007, pitch = Math.max(-0.1, Math.min(1.5705, Math.asin(d[1] / Math.hypot(...d)) + dy * 0.007))
    return { ...c, name: 'custom', pos: [c.target[0] + r * Math.cos(pitch) * Math.sin(yaw), c.target[1] + r * Math.sin(pitch), c.target[2] + r * Math.cos(pitch) * Math.cos(yaw)] }
  })
  const pan = (dx: number, dy: number) => setCam(c => {
    const b = E.basis(c, size[0], size[1]), k = Math.hypot(...[0, 1, 2].map(i => c.target[i] - c.pos[i])) / b.k
    const m = [0, 1, 2].map(i => (-dx * b.r[i] + dy * b.u[i]) * k)
    return { ...c, name: 'custom', pos: c.pos.map((v, i) => v + m[i]) as E.V, target: c.target.map((v, i) => v + m[i]) as E.V }
  })
  const walk = (f: number, s: number) => setCam(c => {
    const b = E.basis(c, size[0], size[1]), { width: W, depth: D } = scene.room
    const x = Math.max(0.2, Math.min(W - 0.2, c.pos[0] + b.f[0] * f + b.r[0] * s)), z = Math.max(0.2, Math.min(D - 0.2, c.pos[2] + b.f[2] * f + b.r[2] * s))
    return { ...c, pos: [x, c.pos[1], z], target: [c.target[0] + x - c.pos[0], c.target[1], c.target[2] + z - c.pos[2]] }
  })
  useEffect(() => { const el = ref.current!; const wheel = (e: WheelEvent) => { e.preventDefault(); orbit(0, 0, e.deltaY > 0 ? 1.1 : 0.9) }; el.addEventListener('wheel', wheel, { passive: false }); return () => el.removeEventListener('wheel', wheel) }, [])

  const inPoly = (x: number, y: number, p: [number, number][]) => p.reduce((c, [ax, ay], i) => { const [bx, by] = p[(i + 1) % p.length]; return ay > y !== by > y && x < ax + ((y - ay) * (bx - ax)) / (by - ay) ? !c : c }, false)
  const xy = (e: React.PointerEvent): [number, number] => { const r = ref.current!.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
  const down = (e: React.PointerEvent) => {
    const [x, y] = xy(e); ref.current!.setPointerCapture(e.pointerId)
    const hit = walking ? undefined : [...hits.current].reverse().find(h => inPoly(x, y, h.poly))
    const it = hit && scene.items.find((i: any) => i.id === hit.id); setSel(it?.id)
    const floor = it && E.floorHit(cam, size[0], size[1], x, y)
    drag.current = { x, y, pan: e.shiftKey || e.button === 2, it, off: floor ? [it.x - floor[0], it.z - floor[1]] : null }
  }
  const move = (e: React.PointerEvent) => {
    const d = drag.current; if (!d) return
    const [x, y] = xy(e), dx = x - d.x, dy = y - d.y; d.x = x; d.y = y
    if (d.it && d.off) {
      const f = E.floorHit(cam, size[0], size[1], x, y); if (!f) return
      const nx = +(f[0] + d.off[0]).toFixed(2), nz = +(f[1] + d.off[1]).toFixed(2)
      setLive((l: any) => {
        const s = l || scene, cur = s.items.find((i: any) => i.id === d.it.id)
        // slide along obstacles instead of passing through them
        const next = [{ ...cur, x: nx, z: nz }, { ...cur, x: nx }, { ...cur, z: nz }].find(c => E.fits(s, c))
        return next ? { ...s, items: s.items.map((i: any) => (i.id === cur.id ? next : i)) } : s
      })
    } else if (d.pan) pan(dx, dy); else orbit(dx, dy)
  }
  const up = () => { drag.current = null; if (live) { change(live); setLive(null) } }

  const edit = (patch: any) => {
    const next = { ...item, ...patch }
    if (!E.fits(scene, next)) return setMsg(t('no_space'))
    setMsg(''); change({ ...scene, items: scene.items.map((i: any) => (i.id === item.id ? next : i)) })
  }
  const place = (base: any) => {
    const spot = E.freeSpot(scene, base); if (!spot) return setMsg(t('no_space'))
    setMsg(''); setSel(spot.id); change({ ...scene, items: [...scene.items, spot] })
  }
  const addModel = (key: string) => { const c = cfg.catalog.find((c: any) => c.model === key); if (c) place({ id: uid(), model: key, name: key, category: c.category, w: c.w, d: c.d, h: c.h, x: 0, z: 0, rot: 0, color: c.color, material: c.material, price: null, source: 'estimated', existing: false }) }
  const remove = () => { change({ ...scene, items: scene.items.filter((i: any) => i.id !== sel) }); setSel(undefined) }
  const keys = (e: React.KeyboardEvent) => {
    const step = { ArrowLeft: [-0.05, 0], ArrowRight: [0.05, 0], ArrowUp: [0, -0.05], ArrowDown: [0, 0.05] }[e.key]
    if (step && walking) { e.preventDefault(); walk(-step[1] * 5, step[0] * 5) }
    else if (step && item) { e.preventDefault(); edit({ x: +(item.x + step[0]).toFixed(2), z: +(item.z + step[1]).toFixed(2) }) }
    else if (e.key === 'Delete' && item) remove()
  }
  const arrange = async () => { setMsg(t('loading')); try { setOptions(await api(`/projects/${project.id}/arrange`, 'POST')); setMsg('') } catch (e: any) { setMsg(e.message) } }
  const label = (c: E.Cam) => t(LABEL[c.name] || c.name)
  const views = E.presets(scene.room)

  return <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
    <div className="space-y-3 min-w-0">
      <div className="flex flex-wrap gap-1.5">
        {views.map(c => <button key={c.name} data-view={c.name} className={'chip ' + (cam.name === c.name ? 'chip-on' : '')} onClick={() => setCam(c)}>{label(c)}</button>)}
        <button className="chip" disabled={!item} data-view="closeup" onClick={() => setCam(E.itemViews(scene.room, item)[3])}>{t('closeup')}</button>
      </div>
      <div className="relative w-full">
        <canvas ref={ref} tabIndex={0} data-testid="stage" style={{ width: size[0], height: size[1], touchAction: 'none' }} className="rounded-2xl border border-zinc-200 cursor-grab"
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onKeyDown={keys} onContextMenu={e => e.preventDefault()} />
        <div className="absolute bottom-3 right-3 flex gap-1">
          {walking && <>{([['↑', 0.3, 0], ['↓', -0.3, 0], ['←', 0, -0.3], ['→', 0, 0.3]] as const).map(([s, f, r]) => <button key={s} className="btn" onClick={() => walk(f, r)}>{s}</button>)}</>}
          <button className="btn" aria-label="zoom in" onClick={() => orbit(0, 0, 0.85)}>＋</button><button className="btn" aria-label="zoom out" onClick={() => orbit(0, 0, 1.18)}>－</button>
        </div>
      </div>
      <p className="hint">{t(walking ? 'walk_controls' : 'controls')}</p>
      <div className="flex flex-wrap gap-2">
        <button className="btn" onClick={undo}>↶ {t('undo')}</button><button className="btn" onClick={redo}>↷ {t('redo')}</button>
        <button className="btn" onClick={() => change({ ...scene, cameras: [...scene.cameras.slice(-29), { ...cam, name: `#${scene.cameras.length + 1}` }] })}>{t('save_view')}</button>
        <button className="btn" onClick={() => download(sceneImage(scene, cam).toDataURL(), `interia-${cam.name}.png`)}>{t('screenshot')}</button>
        <button className="btn" onClick={() => setBest(E.bestAngles(scene))}>{t('best')}</button>
        <button className="btn-dark" onClick={arrange} disabled={!scene.items.length}>{t('arrange')}</button>
      </div>
      {scene.cameras.length > 0 && <div className="flex flex-wrap gap-1.5 items-center"><span className="hint">{t('cameras')}:</span>
        {scene.cameras.map((c: E.Cam, i: number) => <span key={i} className="chip"><button onClick={() => setCam({ ...c, name: 'custom' })}>{c.name}</button>
          <button className="ml-2 text-zinc-400" aria-label={t('delete')} onClick={() => change({ ...scene, cameras: scene.cameras.filter((_: any, j: number) => j !== i) })}>×</button></span>)}</div>}
      {best.length > 0 && <div><p className="hint mb-1">{t('best_note')}</p><div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {best.map(c => <button key={c.name} onClick={() => setCam({ ...c, name: 'custom' })}><Preview scene={scene} cam={c} className="rounded-xl" /></button>)}</div></div>}
      {options.length > 0 && <div className="grid sm:grid-cols-3 gap-3">{options.map((o, i) => <div key={i} className="card p-2">
        <Preview scene={o.scene} cam={views[5]} className="rounded-xl" />
        {o.unplaced.length > 0 && <p className="warn">{t('unplaced')}: {o.unplaced.length}</p>}
        <p className="hint">{t('issues')}: {Object.keys(o.issues).length}</p>
        <button className="btn-dark w-full mt-1" data-testid="use-layout" onClick={() => change(o.scene)}>{t('use')} {i + 1}</button></div>)}</div>}
    </div>
    <aside className="space-y-3">
      {msg && <p className="warn" role="alert">{msg}</p>}
      <div className="card p-3">
        <select className="input" value="" onChange={e => addModel(e.target.value)} data-testid="add-item">
          <option value="">＋ {t('add')}…</option>{cfg.catalog.map((c: any) => <option key={c.model} value={c.model}>{t(c.model)}</option>)}</select>
        <ul className="mt-2 max-h-48 overflow-auto">{scene.items.map((i: any) => <li key={i.id}><button data-item={i.model} className={'w-full text-left rounded-lg px-2 py-1 text-sm ' + (i.id === sel ? 'bg-zinc-900 text-white' : 'hover:bg-zinc-100')} onClick={() => setSel(i.id)}>{t(i.name)}</button></li>)}</ul>
      </div>
      {item && <div className="card p-3 space-y-2" data-testid="inspector">
        <b>{t(item.name)}</b>
        <div className="grid grid-cols-2 gap-2">
          {(['x', 'z', 'w', 'd', 'h'] as const).map(k => <label key={k} className="field">{k === 'w' ? t('width') : k === 'd' ? t('depth') : k === 'h' ? t('height') : k}
            <Num value={item[k]} min={k === 'x' || k === 'z' ? 0 : 0.1} max={k === 'h' ? scene.room.height : 20} onChange={(v: number) => edit({ [k]: v, ...(k === 'x' || k === 'z' ? {} : { source: 'user' }) })} /></label>)}
          <label className="field">{t('source')}<select className="input" value={item.source} onChange={e => edit({ source: e.target.value })}>{['measured', 'user', 'estimated'].map(s => <option key={s} value={s}>{t(s)}</option>)}</select></label>
          <label className="field">{t('color')}<input type="color" className="input h-9" value={item.color} onChange={e => edit({ color: e.target.value })} /></label>
          <label className="field">{t('material')}<select className="input" value={item.material} onChange={e => edit({ material: e.target.value })}>{[...new Set([item.material, 'fabric', 'linen', 'leather', 'velvet', 'wood', 'laminate', 'metal', 'wool', 'ceramic', 'glass'])].map(m => <option key={m}>{m}</option>)}</select></label>
          <label className="field">{t('price')}<Num value={item.price} step={1} max={1e12} onChange={(v: number) => edit({ price: v })} /></label>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn" data-testid="rotate" onClick={() => edit({ rot: (item.rot + 90) % 360 })}>⟳ {t('rotate')}</button>
          <button className="btn" data-testid="duplicate" onClick={() => place({ ...item, id: uid() })}>{t('duplicate')}</button>
          <button className="btn text-red-600" data-testid="delete-item" onClick={remove}>{t('delete')}</button>
        </div>
        <div className="flex flex-wrap gap-1">{E.itemViews(scene.room, item).map(c => <button key={c.name} className="chip" onClick={() => setCam(c)}>{t(c.name)}</button>)}</div>
      </div>}
      <div className="card p-3 grid grid-cols-2 gap-2">
        <label className="field">{t('wall_color')}<input type="color" className="input h-9" value={scene.wall_color} onChange={e => change({ ...scene, wall_color: e.target.value })} /></label>
        <label className="field">{t('floor_color')}<input type="color" className="input h-9" value={scene.floor_color} onChange={e => change({ ...scene, floor_color: e.target.value })} /></label>
      </div>
      <div className="card p-3 text-sm" data-testid="issues"><b>{t('issues')}</b>
        {Object.keys(project.issues).length === 0 ? <p className="hint">{t('no_issues')}</p> : Object.entries(project.issues).map(([id, list]: any) => <p key={id} className="warn">{t(scene.items.find((i: any) => i.id === id)?.name || '')}: {list.map((x: string) => t(x)).join(', ')}</p>)}
      </div>
    </aside>
  </div>
}
