import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Ctx, useApp, api, DICT, download, sceneImage, Preview, Slider, Num } from './base'
import * as E from './engine'
import Editor from './editor'

const go = (h: string) => { location.hash = h }
const uid = () => Math.random().toString(36).slice(2, 12)
const errorText = (t: any, e: any) => { const k = 'err_' + e.message; return t(k) === k ? `${t('err_generic')}: ${e.message}` : t(k) }

function Landing() {
  const { t, cfg, user } = useApp()
  const room = { width: 4.5, depth: 4, height: 2.7 }
  const mk = (model: string, x: number, z: number, rot = 0, color?: string) => { const c = cfg.catalog.find((c: any) => c.model === model); return { ...c, id: model, x, z, rot, color: color || c.color } }
  const base = { room, openings: [{ type: 'window', wall: 'back', offset: 1.4, width: 1.6, height: 1.3, sill: 0.9 }] }
  const cam = E.presets(room)[6]
  const before = sceneImage({ ...base, wall_color: '#dddbd6', floor_color: '#9d8a76', items: [mk('sofa3', 3, 2.9, 25, '#6d5f55'), mk('coffee_table', 1.1, 1, 70), mk('bookshelf', 1.2, 3.2, 200), mk('floor_lamp', 3.9, 0.5)] }, cam, 1000, 750).toDataURL()
  const after = sceneImage({ ...base, wall_color: '#ebe5da', floor_color: '#b89a72', items: [mk('rug', 2.25, 1.75, 0, '#cbbfae'), mk('sofa3', 2.25, 3.3, 180, '#cbbfae'), mk('coffee_table', 2.25, 2.05, 0, '#7a5c40'), mk('tv_stand', 2.25, 0.22), mk('bookshelf', 0.18, 1.2, 90), mk('floor_lamp', 0.35, 3.4), mk('plant', 4.15, 0.4)] }, cam, 1000, 750).toDataURL()
  const start = () => go(user ? '/new' : '/login')
  return <div className="space-y-20 py-10">
    <section className="grid gap-10 md:grid-cols-2 items-center">
      <div><h1 className="text-4xl md:text-6xl font-light tracking-tight">{t('hero_title')}</h1><p className="mt-5 text-lg text-zinc-500">{t('hero_sub')}</p>
        <button className="btn-dark mt-7 !px-6 !py-3" onClick={start}>{t('upload_room')}</button></div>
      <div><Slider before={before} after={after} /><p className="hint mt-2">{t('demo_caption')}</p></div>
    </section>
    {[['how', ['how_1', 'how_2', 'how_3']], ['capabilities', ['cap_1', 'cap_2', 'cap_3']]].map(([h, list]: any) => <section key={h}><h2 className="h2">{t(h)}</h2>
      <div className="grid md:grid-cols-3 gap-4">{list.map((k: string, i: number) => <div className="card p-6" key={k}><div className="text-3xl font-light text-zinc-300">0{i + 1}</div><p className="mt-2">{t(k)}</p></div>)}</div></section>)}
    <section><h2 className="h2">{t('examples')}</h2><Styles limit={6} /></section>
    <section><h2 className="h2">{t('pricing')}</h2><div className="card p-6 max-w-lg">{t('price_free')}</div></section>
    <section><h2 className="h2">{t('faq')}</h2>{[1, 2].map(n => <details key={n} className="card p-4 mb-2"><summary>{t('q' + n)}</summary><p className="mt-2 text-zinc-500">{t('a' + n)}</p></details>)}</section>
    <footer className="border-t border-zinc-200 pt-6 text-sm text-zinc-400">{t('footer')}</footer>
  </div>
}
function Styles({ limit = 99 }) {
  const { t, cfg } = useApp()
  return <div className="grid grid-cols-2 md:grid-cols-3 gap-4">{Object.entries(cfg.styles).slice(0, limit).map(([k, p]: any) => <div key={k} className="card overflow-hidden">
    <div className="flex h-28">{p.map((c: string, i: number) => <div key={i} style={{ background: c, flex: i < 2 ? 3 : 1 }} />)}</div><p className="p-3">{t(k)}</p></div>)}</div>
}
function Library() {
  const { t, cfg } = useApp()
  return <><h1 className="h1">{t('library')}</h1><div className="grid grid-cols-2 md:grid-cols-4 gap-4">{cfg.catalog.map((c: any) => {
    const room = { width: c.w + 0.4, depth: c.d + 0.4, height: 2.7 }, it = { ...c, id: c.model, x: room.width / 2, z: room.depth / 2, rot: 0 }
    const scene = { room, openings: [], items: [it], wall_color: '#f4f4f5', floor_color: '#e4e4e7' }
    return <div className="card overflow-hidden" key={c.model}><Preview scene={scene} cam={E.itemViews(room, it)[2]} />
      <div className="p-3 text-sm"><b>{t(c.model)}</b><p className="hint">{t(c.category)} · {c.w}×{c.d}×{c.h} m · {c.material}</p></div></div>
  })}</div></>
}
function Auth() {
  const { t, setUser } = useApp()
  const [mode, setMode] = useState('login'), [email, setEmail] = useState(''), [password, setPassword] = useState(''), [err, setErr] = useState('')
  const submit = async (e: React.FormEvent) => { e.preventDefault(); setErr(''); try { setUser(await api('/auth/' + mode, 'POST', { email, password })); go('/dashboard') } catch (e: any) { setErr(errorText(t, e)) } }
  return <form onSubmit={submit} className="card p-6 max-w-sm mx-auto mt-16 space-y-3">
    <h1 className="text-2xl font-light">{t(mode)}</h1>
    <label className="field">{t('email')}<input className="input" name="email" type="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
    <label className="field">{t('password')}<input className="input" name="password" type="password" minLength={8} required value={password} onChange={e => setPassword(e.target.value)} /></label>
    {err && <p className="warn" role="alert">{err}</p>}
    <button className="btn-dark w-full">{t(mode)}</button>
    <button type="button" className="text-sm underline" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>{t(mode === 'login' ? 'register' : 'login')}</button>
  </form>
}
function NewProject() {
  const { t, cfg } = useApp()
  const [f, set] = useState({ name: '', room_type: 'living', description: '' }), [err, setErr] = useState('')
  return <form className="card p-6 max-w-lg space-y-3" onSubmit={async e => { e.preventDefault(); try { go('/project/' + (await api('/projects', 'POST', f)).id) } catch (e: any) { setErr(errorText(t, e)) } }}>
    <h1 className="text-2xl font-light">{t('new_project')}</h1>
    <label className="field">{t('name')}<input className="input" name="name" required maxLength={100} value={f.name} onChange={e => set({ ...f, name: e.target.value })} /></label>
    <label className="field">{t('room_type')}<select className="input" name="room_type" value={f.room_type} onChange={e => set({ ...f, room_type: e.target.value })}>{cfg.room_types.map((r: string) => <option key={r} value={r}>{t(r)}</option>)}</select></label>
    <label className="field">{t('description')}<textarea className="input" value={f.description} onChange={e => set({ ...f, description: e.target.value })} /></label>
    {err && <p className="warn">{err}</p>}<button className="btn-dark">{t('create')}</button>
  </form>
}
function Projects() {
  const { t } = useApp(); const [list, set] = useState<any[] | null>(null), [err, setErr] = useState('')
  const load = () => api('/projects').then(set).catch(e => setErr(errorText(t, e)))
  useEffect(() => { load() }, [])
  const act = async (fn: () => Promise<any>) => { try { await fn(); await load() } catch (e: any) { setErr(errorText(t, e)) } }
  return <><div className="flex justify-between items-center"><h1 className="h1">{t('my_projects')}</h1><button className="btn-dark" onClick={() => go('/new')}>＋ {t('new_project')}</button></div>
    {err && <p className="warn">{err}</p>}{!list ? <p>{t('loading')}</p> : !list.length ? <p className="hint">{t('empty')}</p> :
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">{list.map(p => <div className="card overflow-hidden" key={p.id}>
        <button className="block w-full aspect-[4/3] bg-zinc-100" onClick={() => go('/project/' + p.id)}>{p.cover && <img className="h-full w-full object-cover" src={`/api/projects/${p.id}/photos/${p.cover}`} alt="" />}</button>
        <div className="p-3"><b>{p.name}</b><p className="hint">{t(p.room_type)} · {new Date(p.updated_at).toLocaleString()}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button className="btn-dark" onClick={() => go('/project/' + p.id)}>{t('open')}</button>
            <button className="btn" onClick={() => { const name = prompt(t('name'), p.name)?.trim(); if (name) act(() => api('/projects/' + p.id, 'PATCH', { name })) }}>{t('rename')}</button>
            <button className="btn" onClick={() => act(() => api(`/projects/${p.id}/duplicate`, 'POST'))}>{t('duplicate')}</button>
            <button className="btn text-red-600" onClick={() => { if (confirm(t('confirm_delete'))) act(() => api('/projects/' + p.id, 'DELETE')) }}>{t('delete')}</button>
          </div></div></div>)}</div>}</>
}

function Room({ project, scene, change, apply, job, run }: any) {
  const { t, cfg } = useApp(); const [err, setErr] = useState(''), [pick, setPick] = useState<any>({}), [edits, setEdits] = useState<any>({})
  const upload = async (files: FileList | File[]) => {
    setErr('')
    for (const f of Array.from(files)) { const fd = new FormData(); fd.append('file', f); try { apply(await api(`/projects/${project.id}/photos`, 'POST', fd), false) } catch (e: any) { setErr(`${f.name}: ${errorText(t, e)}`) } }
  }
  const room = scene.room
  const openings = (list: any[]) => change({ ...scene, openings: list })
  const det = (i: number) => ({ ...project.analysis.furniture[i], ...edits[i] })
  const addDetected = () => {
    let next = scene; const missed: string[] = []
    project.analysis.furniture.forEach((_: any, i: number) => {
      if (!pick[i]) return
      const d = det(i), base = { id: uid(), model: d.category === 'sofa' ? 'sofa3' : d.category, name: d.name, category: d.category, w: d.width, d: d.depth, h: Math.min(d.height, room.height), x: +(d.x_ratio * room.width).toFixed(2), z: +(d.z_ratio * room.depth).toFixed(2), rot: d.rotation % 360, color: d.color, material: d.material.slice(0, 30), price: null, source: 'estimated', existing: true }
      const spot = E.fits(next, base) ? base : E.freeSpot(next, base)
      if (spot) next = { ...next, items: [...next.items, spot] }; else missed.push(d.name)
    })
    change(next); setPick({}); setErr(missed.length ? `${t('no_space')}: ${missed.join(', ')}` : '')
  }
  return <div className="grid lg:grid-cols-2 gap-4">
    <div className="card p-4"><h3 className="h3">{t('photos')}</h3>
      <label className="block border-2 border-dashed border-zinc-300 rounded-2xl p-8 text-center text-sm cursor-pointer" onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); upload(e.dataTransfer.files) }}>
        {t('drop')}<input type="file" className="hidden" data-testid="upload" multiple accept="image/jpeg,image/png,image/webp" onChange={e => { upload(e.target.files!); e.target.value = '' }} /></label>
      {err && <p className="warn mt-2" role="alert">{err}</p>}
      <div className="grid grid-cols-3 gap-2 mt-3">{project.photos.map((p: any) => <div key={p.id} className="relative">
        <a href={`/api/projects/${project.id}/photos/${p.id}`} target="_blank"><img data-testid="photo" className="rounded-xl aspect-square object-cover" src={`/api/projects/${project.id}/photos/${p.id}`} alt={p.filename} /></a>
        <button className="absolute top-1 right-1 btn !px-2 !py-0" aria-label={t('delete')} onClick={async () => apply(await api(`/projects/${project.id}/photos/${p.id}`, 'DELETE'), false)}>×</button></div>)}</div>
      <button className="btn-dark mt-3" disabled={!cfg.providers.vision.configured || !project.photos.length || !!job} onClick={() => run(`/projects/${project.id}/analyze`)}>{t('analyze')}</button>
    </div>
    <div className="card p-4"><h3 className="h3">{t('dimensions')}</h3>
      <div className="grid grid-cols-4 gap-2">{(['width', 'depth', 'height'] as const).map(k => <label className="field" key={k}>{t(k)}<Num value={room[k]} min={k === 'height' ? 2 : 1.5} max={k === 'height' ? 6 : 20} onChange={(v: number) => change({ ...scene, room: { ...room, [k]: v, source: room.source === 'estimated' ? 'user' : room.source } })} /></label>)}
        <label className="field">{t('source')}<select className="input" value={room.source} onChange={e => change({ ...scene, room: { ...room, source: e.target.value } })}>{['measured', 'user', 'estimated'].map(s => <option key={s} value={s}>{t(s)}</option>)}</select></label></div>
      <h3 className="h3 mt-4">{t('openings')}</h3>
      {scene.openings.map((o: any) => { const set = (p: any) => openings(scene.openings.map((x: any) => x.id === o.id ? { ...x, ...p, source: p.source || 'user' } : x)); return <div key={o.id} className="grid grid-cols-3 sm:grid-cols-7 gap-1 mb-2 items-end">
        <b className="text-sm self-center">{t(o.type)}</b>
        <label className="field">{t('wall')}<select className="input" value={o.wall} onChange={e => set({ wall: e.target.value })}>{['back', 'front', 'left', 'right'].map(w => <option key={w} value={w}>{t(w)}</option>)}</select></label>
        {['offset', 'width', 'height', 'sill'].map(k => <label className="field" key={k}>{t(k)}<Num value={o[k]} min={k === 'offset' || k === 'sill' ? 0 : 0.3} max={k === 'sill' ? 3 : k === 'height' ? 4 : k === 'width' ? 6 : 20} onChange={(v: number) => set({ [k]: v })} /></label>)}
        <button className="btn" onClick={() => openings(scene.openings.filter((x: any) => x.id !== o.id))}>×</button></div> })}
      <div className="flex gap-2">{(['door', 'window'] as const).map(type => <button key={type} className="btn" data-testid={'add-' + type} onClick={() => openings([...scene.openings, { id: uid(), type, wall: type === 'door' ? 'front' : 'back', offset: type === 'door' ? 0.2 : 1.2, width: type === 'door' ? 0.9 : 1.4, height: type === 'door' ? 2.1 : 1.3, sill: type === 'door' ? 0 : 0.9, source: 'estimated' }])}>＋ {t(type)}</button>)}</div>
    </div>
    {project.analysis && <div className="card p-4 lg:col-span-2"><h3 className="h3">{t('analysis')} · {project.analysis.provider}</h3><p className="hint">{project.analysis.notes}</p>
      {project.analysis.furniture.map((_: any, i: number) => { const d = det(i), set = (p: any) => setEdits({ ...edits, [i]: { ...edits[i], ...p } }); return <div key={i} className="grid grid-cols-3 sm:grid-cols-7 gap-2 items-end mb-2">
        <input type="checkbox" checked={!!pick[i]} onChange={e => setPick({ ...pick, [i]: e.target.checked })} aria-label={d.name} />
        <input className="input" value={d.name} maxLength={80} onChange={e => set({ name: e.target.value })} />
        <select className="input" value={d.category} onChange={e => set({ category: e.target.value })}>{[...new Set(cfg.catalog.map((c: any) => c.category))].map((c: any) => <option key={c} value={c}>{t(c)}</option>)}</select>
        {['width', 'depth', 'height'].map(k => <label key={k} className="field">{t(k)}<Num value={d[k]} min={0.1} max={4} onChange={(v: number) => set({ [k]: v })} /></label>)}
        <span className="hint">{t('confidence')} {Math.round(d.confidence * 100)}%</span></div> })}
      <button className="btn-dark" onClick={addDetected}>{t('apply')}</button></div>}
  </div>
}

function Designs({ project, scene, change, job, run, apply }: any) {
  const { t, cfg, lang } = useApp(); const [style, setStyle] = useState('japandi'), [sel, setSel] = useState<string>(), [busy, setBusy] = useState(false), [err, setErr] = useState('')
  const c = project.concepts.find((c: any) => c.id === sel) || project.concepts[0], cam = E.presets(scene.room)[6]
  const generate = async () => { setBusy(true); setErr(''); try { apply(await api(`/projects/${project.id}/concepts`, 'POST', { style }), false); setSel(undefined) } catch (e: any) { setErr(errorText(t, e)) } setBusy(false) }
  const photo = project.photos[0]
  return <div className="space-y-4">
    <div className="card p-4 flex flex-wrap gap-2 items-end"><label className="field">{t('style')}<select className="input" name="style" value={style} onChange={e => setStyle(e.target.value)}>{Object.keys(cfg.styles).map(s => <option key={s} value={s}>{t(s)}</option>)}</select></label>
      <button className="btn-dark" data-testid="generate" disabled={busy} onClick={generate}>{busy ? t('loading') : t('generate')}</button><span className="hint">{t('rules_note')}</span>{err && <p className="warn">{err}</p>}</div>
    <div className="grid sm:grid-cols-3 gap-3">{project.concepts.slice(0, 9).map((k: any) => <button key={k.id} data-concept={k.kind} onClick={() => setSel(k.id)} className={'card p-2 text-left ' + (c?.id === k.id ? 'ring-2 ring-zinc-900' : '')}>
      <Preview scene={k.data.scene} cam={cam} className="rounded-xl" /><b className="block mt-2">{t(k.kind)}</b><span className="hint">{t(k.style)}</span></button>)}</div>
    {c && <div className="grid lg:grid-cols-2 gap-4">
      <div className="space-y-3">
        {c.image && photo && <><h3 className="h3">{t('photo_vs')}</h3><Slider before={`/api/projects/${project.id}/photos/${photo.id}`} after={`/api/projects/${project.id}/concepts/${c.id}/image`} /></>}
        <h3 className="h3">{t('layout_vs')}</h3><Slider before={sceneImage(scene, cam, 1000, 750).toDataURL()} after={sceneImage(c.data.scene, cam, 1000, 750).toDataURL()} />
        <div className="grid grid-cols-2 gap-2"><Preview scene={scene} cam={E.presets(scene.room)[5]} /><Preview scene={c.data.scene} cam={E.presets(scene.room)[5]} /></div>
      </div>
      <div className="card p-4 space-y-2 text-sm self-start">
        <h3 className="h3">{t(c.kind)} · {t(c.style)}</h3>
        <div className="flex gap-1">{c.data.palette.map((p: string, i: number) => <span key={i} title={p} className="h-8 w-8 rounded-full border" style={{ background: p }} />)}</div>
        {c.data.materials && <p>{t('material')}: {c.data.materials} · {t('lighting')}: {c.data.lighting.replace('_', ' ')}</p>}
        <p>{t('new_items')}: {c.data.new_items.map((m: string) => t(m)).join(', ') || '—'}</p>
        <p>{t('budget')}: {c.data.budget.known_total} ({c.data.budget.unpriced} {t('unpriced')})</p>
        {c.data.unplaced.length > 0 && <p className="warn">{t('unplaced')}: {c.data.unplaced.length}</p>}
        {c.data.explanation && <p>{c.data.explanation}</p>}
        <div className="flex flex-wrap gap-2">
          <button className="btn-dark" data-testid="use-concept" onClick={() => change(c.data.scene)}>{t('use')}</button>
          <button className="btn" disabled={!cfg.providers.image.configured || !photo || !!job} onClick={() => run(`/projects/${project.id}/concepts/${c.id}/render`)}>{t('ai_render')}</button>
          <button className="btn" disabled={!cfg.providers.text.configured || !!job} onClick={() => run(`/projects/${project.id}/concepts/${c.id}/explain?lang=${lang}`)}>{t('ai_explain')}</button>
        </div>
      </div></div>}
  </div>
}

function Export({ project, scene, change, apply }: any) {
  const { t, lang } = useApp(); const [label, setLabel] = useState(''), [ver, setVer] = useState<any>(null)
  const views = () => {
    const list = [...E.presets(scene.room), ...E.bestAngles(scene), ...scene.cameras], cols = 3
    const c = document.createElement('canvas'); c.width = cols * 800; c.height = Math.ceil(list.length / cols) * 600; const g = c.getContext('2d')!
    list.forEach((v, i) => { const x = (i % cols) * 800, y = Math.floor(i / cols) * 600; g.drawImage(sceneImage(scene, v, 800, 600), x, y); g.fillStyle = '#18181b'; g.font = '24px sans-serif'; g.fillText(t(({ front: 'front_view', left: 'left_view', right: 'right_view' } as any)[v.name] || v.name), x + 16, y + 34) })
    download(c.toDataURL(), 'interia-views.png')
  }
  const beforeAfter = () => {
    const prev = project.concepts[0]; const cam = E.presets(scene.room)[6]
    const c = document.createElement('canvas'); c.width = 2400; c.height = 900; const g = c.getContext('2d')!
    g.drawImage(sceneImage(prev ? project.scene : scene, cam, 1200, 900), 0, 0); g.drawImage(sceneImage(prev ? prev.data.scene : scene, cam, 1200, 900), 1200, 0)
    g.fillStyle = '#18181b'; g.font = '36px sans-serif'; g.fillText(t('before'), 24, 48); g.fillText(t('after'), 1224, 48)
    download(c.toDataURL(), 'interia-before-after.png')
  }
  const csv = () => {
    const cell = (v: any) => { let s = String(v ?? ''); if (/^[=+\-@]/.test(s)) s = "'" + s; return `"${s.replace(/"/g, '""')}"` }
    const rows = [['name', 'category', 'width_m', 'depth_m', 'height_m', 'x_m', 'z_m', 'rotation', 'material', 'price', 'dimension_source'],
      ...scene.items.map((i: any) => [t(i.name), i.category, i.w, i.d, i.h, i.x, i.z, i.rot, i.material, i.price, i.source])]
    download(URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cell).join(',')).join('\n')], { type: 'text/csv' })), 'interia-furniture.csv')
  }
  return <div className="grid lg:grid-cols-2 gap-4">
    <div className="card p-4 flex flex-col gap-2"><h3 className="h3">{t('tab_export')}</h3>
      <button className="btn" data-testid="x-views" onClick={views}>{t('export_views')}</button>
      <button className="btn" data-testid="x-compare" onClick={beforeAfter}>{t('export_compare')}</button>
      <button className="btn" data-testid="x-plan" onClick={() => download(sceneImage(scene, E.presets(scene.room)[5], 1600, 1600).toDataURL(), 'interia-plan.png')}>{t('export_plan')}</button>
      <button className="btn" data-testid="x-csv" onClick={csv}>{t('export_csv')}</button>
      <a className="btn text-center" data-testid="x-pdf" href={`/api/projects/${project.id}/report.pdf?lang=${lang}`}>{t('export_pdf')}</a></div>
    <div className="card p-4"><h3 className="h3">{t('versions')}</h3>
      <div className="flex gap-2 mb-3"><input className="input" name="version" placeholder={t('name')} maxLength={80} value={label} onChange={e => setLabel(e.target.value)} />
        <button className="btn-dark" data-testid="save-version" onClick={async () => { apply(await api(`/projects/${project.id}/versions`, 'POST', { label }), false); setLabel('') }}>{t('save_version')}</button></div>
      {project.versions.map((v: any) => <div key={v.id} className="flex justify-between gap-2 py-1 text-sm"><span>{v.label}</span><span className="flex gap-1">
        <button className="btn" onClick={() => setVer(v)}>{t('compare')}</button><button className="btn" data-testid="restore" onClick={() => change(v.scene)}>{t('restore')}</button></span></div>)}
      {ver && <div className="mt-3"><Slider before={sceneImage(ver.scene, E.presets(ver.scene.room)[6], 1000, 750).toDataURL()} after={sceneImage(scene, E.presets(scene.room)[6], 1000, 750).toDataURL()} /><p className="hint">{ver.label} ↔ {t('after')}</p></div>}
    </div></div>
}

function Project({ id }: { id: string }) {
  const { t } = useApp()
  const [project, setProject] = useState<any>(null), [scene, setScene] = useState<any>(null), [tab, setTab] = useState('room')
  const [status, setStatus] = useState('saved'), [job, setJob] = useState<any>(null), [err, setErr] = useState('')
  const hist = useRef<{ past: any[]; future: any[] }>({ past: [], future: [] })
  const st = useRef<any>({ rev: 0, pending: null, timer: 0, busy: false })
  const apply = (p: any, withScene = true) => { st.current.rev = p.revision; setProject(p); if (withScene) setScene(p.scene) }
  const load = () => api('/projects/' + id).then(p => { apply(p); setErr('') }).catch(e => setErr(errorText(t, e)))
  const flush = async () => {
    const s = st.current; clearTimeout(s.timer); if (s.busy || !s.pending) return
    s.busy = true; const sent = s.pending; s.pending = null
    try { const p = await api('/projects/' + id, 'PATCH', { scene: sent, revision: s.rev }); s.rev = p.revision; setProject(p); if (!s.pending) setStatus('saved') }
    catch (e: any) { if (e.status === 409) { s.pending = null; await load() } else s.pending = s.pending || sent; setStatus('save_failed') }
    s.busy = false; if (s.pending && s.timer !== -1) s.timer = window.setTimeout(flush, 500)
  }
  const save = (next: any) => { st.current.pending = next; setStatus('saving'); clearTimeout(st.current.timer); st.current.timer = window.setTimeout(flush, 600) }
  const change = (next: any) => { hist.current.past = [...hist.current.past.slice(-60), scene]; hist.current.future = []; setScene(next); save(next) }
  const step = (from: 'past' | 'future') => { const h = hist.current, to = from === 'past' ? 'future' : 'past'; const next = h[from].pop(); if (!next) return; h[to].push(scene); setScene(next); save(next) }
  useEffect(() => { load(); const warn = (e: any) => { if (st.current.pending) e.preventDefault() }; addEventListener('beforeunload', warn); return () => { removeEventListener('beforeunload', warn); flush() } }, [id])
  useEffect(() => {
    if (!job || job.status === 'failed') return
    const timer = setTimeout(async () => { try { const j = await api('/jobs/' + job.id); if (j.status === 'done') { setJob(null); apply(await api('/projects/' + id), false) } else setJob(j) } catch { setJob({ ...job }) } }, 1000)
    return () => clearTimeout(timer)
  }, [job])
  const run = async (path: string) => { setErr(''); try { await flush(); setJob(await api(path, 'POST')) } catch (e: any) { setErr(errorText(t, e)) } }
  if (!project || !scene) return <p>{err || t('loading')}</p>
  const props = { project, scene, change, apply, job: job && job.status !== 'failed' ? job : null, run }
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center gap-3"><h1 className="h1 !mb-0">{project.name}</h1><span className="hint" data-testid="save-status">{t(status)}</span>
      {status === 'save_failed' && <button className="btn" onClick={() => save(scene)}>{t('retry')}</button>}</div>
    <div className="flex gap-1 flex-wrap">{['room', 'editor', 'designs', 'export'].map(k => <button key={k} data-tab={k} className={'chip !px-4 !py-2 ' + (tab === k ? 'chip-on' : '')} onClick={async () => { await flush(); setTab(k) }}>{t('tab_' + k)}</button>)}</div>
    {err && <p className="warn" role="alert">{err}</p>}
    {job && <p className="card p-3 text-sm">{t('job_' + job.status)} {job.error} {job.status !== 'failed' && <progress max={100} value={job.progress || 5} />}</p>}
    {tab === 'room' ? <Room {...props} /> : tab === 'editor' ? <Editor {...props} undo={() => step('past')} redo={() => step('future')} /> : tab === 'designs' ? <Designs {...props} /> : <Export {...props} />}
  </div>
}

function Settings() {
  const { t, cfg, lang, setLang } = useApp()
  return <div className="max-w-xl space-y-4"><h1 className="h1">{t('settings')}</h1>
    <div className="card p-4"><label className="field">{t('language')}<select className="input" value={lang} onChange={e => setLang(e.target.value)}><option value="uz">O‘zbekcha</option><option value="en">English</option><option value="ru">Русский</option></select></label></div>
    <div className="card p-4 text-sm"><h3 className="h3">{t('providers')}</h3>{Object.entries(cfg.providers).map(([k, v]: any) => <p key={k}>{k}: {v.configured ? `${t('on')} (${v.name})` : `${t('off')} — ${v.reason}`}</p>)}</div></div>
}
function Admin() {
  const { t } = useApp(); const [d, set] = useState<any>(null), [err, setErr] = useState('')
  const load = () => api('/admin').then(set).catch(e => setErr(errorText(t, e)))
  useEffect(() => { load() }, [])
  if (!d) return <p>{err || t('loading')}</p>
  const act = async (path: string, method: string, body: any) => { try { await api(path, method, body); await load() } catch (e: any) { setErr(errorText(t, e)) } }
  return <div className="space-y-4"><h1 className="h1">{t('admin')}</h1>{err && <p className="warn">{err}</p>}
    <div className="grid grid-cols-2 md:grid-cols-6 gap-3">{Object.entries(d.stats).map(([k, v]: any) => <div className="card p-3" key={k}><p className="hint">{k}</p><p className="text-2xl font-light">{v}</p></div>)}</div>
    <div className="card p-4 text-sm"><h3 className="h3">{t('providers')}</h3>{Object.entries(d.providers).map(([k, v]: any) => <p key={k}>{k}: {v.configured ? v.name : v.reason}</p>)}
      <p className="mt-2">{t('registration')}: <button className="btn" onClick={() => act('/admin/settings', 'PUT', { registration: d.settings.registration === 'open' ? 'closed' : 'open' })}>{t('reg_' + d.settings.registration)}</button></p></div>
    <div className="card p-4 overflow-auto"><h3 className="h3">{t('users')}</h3><table className="w-full text-sm"><tbody>{d.users.map((u: any) => <tr key={u.id} className="border-t"><td>{u.email}</td><td>{u.role}</td>
      <td><select className="input" value={u.plan} onChange={e => act('/admin/users/' + u.id, 'PATCH', { plan: e.target.value })}><option>free</option><option>pro</option></select></td>
      <td><button className="btn" onClick={() => act('/admin/users/' + u.id, 'PATCH', { disabled: !u.disabled })}>{t(u.disabled ? 'enable' : 'disable')}</button></td></tr>)}</tbody></table></div>
    {(['jobs', 'errors'] as const).map(k => <div key={k} className="card p-4 text-xs overflow-auto max-h-72"><h3 className="h3">{t(k)}</h3>{d[k].length === 0 ? <p className="hint">{t('empty')}</p> : d[k].map((r: any, i: number) => <pre key={i} className="whitespace-pre-wrap border-t py-1">{k === 'jobs' ? `${r.updated_at} ${r.kind} ${r.status} ${r.error || ''}` : `${r.created_at} ${r.message}`}</pre>)}</div>)}
  </div>
}

function App() {
  const read = () => { try { return localStorage.getItem('lang') || 'uz' } catch { return 'uz' } }
  const [lang, setL] = useState(read), [user, setUser] = useState<any>(undefined), [cfg, setCfg] = useState<any>(null), [route, setRoute] = useState(location.hash.slice(1) || '/'), [down, setDown] = useState(false)
  const setLang = (l: string) => { try { localStorage.setItem('lang', l) } catch {} setL(l) }
  const t = (k: string) => DICT[lang]?.[k] ?? k
  useEffect(() => { const f = () => setRoute(location.hash.slice(1) || '/'); addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  useEffect(() => { api('/config').then(setCfg).catch(() => setDown(true)); api('/me').then(setUser).catch(() => setUser(null)) }, [])
  useEffect(() => { document.documentElement.lang = lang }, [lang])
  if (down) return <p className="p-8">{t('err_generic')} <button className="btn" onClick={() => location.reload()}>{t('retry')}</button></p>
  if (!cfg || user === undefined) return <p className="p-8">{t('loading')}</p>
  const demo = Object.values(cfg.providers).every((p: any) => !p.configured)
  const nav = [['/dashboard', 'dashboard'], ['/new', 'new_project'], ['/projects', 'my_projects'], ['/library', 'library'], ['/inspiration', 'inspiration'], ['/settings', 'settings'], ...(user?.role === 'admin' ? [['/admin', 'admin']] : [])]
  const open = ['/', '/library', '/inspiration', '/settings']
  const page = !user && !open.includes(route) ? <Auth /> : route === '/' ? <Landing /> : route === '/library' ? <Library /> : route === '/inspiration' ? <><h1 className="h1">{t('inspiration')}</h1><Styles /></>
    : route === '/settings' ? <Settings /> : route === '/new' ? <NewProject /> : route === '/dashboard' || route === '/projects' ? <Projects key={route} /> : route.startsWith('/project/') ? <Project key={route} id={route.slice(9)} /> : route === '/admin' && user.role === 'admin' ? <Admin /> : <Landing />
  return <Ctx.Provider value={{ t, cfg, user, setUser, lang, setLang }}>
    <header className="sticky top-0 z-10 border-b border-zinc-200 bg-white/90 backdrop-blur"><div className="mx-auto max-w-7xl px-4 py-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
      <a href="#/" className="font-semibold tracking-[.2em]">INTERIA AI</a>
      <nav className="order-last w-full flex gap-4 overflow-x-auto whitespace-nowrap md:order-none md:w-auto md:flex-1 md:flex-wrap">{nav.map(([h, k]) => <a key={h} href={'#' + h} className={route === h ? 'font-medium' : 'text-zinc-500'}>{t(k)}</a>)}</nav>
      <select aria-label={t('language')} className="input !w-auto ml-auto md:ml-0" value={lang} onChange={e => setLang(e.target.value)}>{['uz', 'en', 'ru'].map(l => <option key={l} value={l}>{l.toUpperCase()}</option>)}</select>
      {user ? <button className="btn" onClick={async () => { await api('/auth/logout', 'POST'); setUser(null); go('/') }}>{t('logout')}</button> : <a className="btn" href="#/login">{t('login')}</a>}
    </div></header>
    {demo && <p className="bg-amber-50 border-b border-amber-200 text-amber-900 text-center text-sm py-2 px-4" data-testid="demo">{t('demo_mode')}</p>}
    <main className="mx-auto max-w-7xl px-4 py-6">{page}</main>
  </Ctx.Provider>
}
createRoot(document.getElementById('root')!).render(<App />)
