import React, { createContext, useContext, useEffect, useRef, useState } from 'react'
import uz from './i18n/uz.json'; import en from './i18n/en.json'; import ru from './i18n/ru.json'
import { render, Cam } from './engine'
export const DICT: any = { uz, en, ru }
export const Ctx = createContext<any>(null)
export const useApp = () => useContext(Ctx)

export async function api(path: string, method = 'GET', body?: any) {
  const form = body instanceof FormData
  const r = await fetch('/api' + path, { method, credentials: 'same-origin',
    headers: { 'x-interia': '1', ...(body && !form ? { 'content-type': 'application/json' } : {}) },
    body: form ? body : body ? JSON.stringify(body) : undefined })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) { const e: any = new Error(data.error || 'generic'); e.status = r.status; throw e }
  return data
}
export const download = (url: string, name: string) => { const a = document.createElement('a'); a.href = url; a.download = name; a.click() }

export function sceneImage(scene: any, cam: Cam, w = 1600, h = 1200) {
  const c = document.createElement('canvas'); c.width = w; c.height = h
  render(c.getContext('2d')!, w, h, scene, cam)
  return c
}
export function Preview({ scene, cam, className = '' }: any) {
  const [src, set] = useState('')
  useEffect(() => { set(sceneImage(scene, cam, 800, 600).toDataURL()) }, [JSON.stringify([scene, cam])])
  return <img src={src} className={'w-full aspect-[4/3] object-cover ' + className} alt="" />
}
export function Slider({ before, after }: { before: string; after: string }) {
  const { t } = useApp(); const [v, set] = useState(50)
  return <div className="relative aspect-[4/3] overflow-hidden rounded-2xl border border-zinc-200 bg-zinc-100 select-none">
    <img src={after} className="absolute inset-0 h-full w-full object-cover" alt={t('after')} />
    <img src={before} className="absolute inset-0 h-full w-full object-cover" style={{ clipPath: `inset(0 ${100 - v}% 0 0)` }} alt={t('before')} />
    <div className="absolute inset-y-0 w-0.5 bg-white shadow" style={{ left: v + '%' }} />
    <span className="tag left-3">{t('before')}</span><span className="tag right-3">{t('after')}</span>
    <input type="range" min={0} max={100} value={v} onChange={e => set(+e.target.value)} aria-label="compare" className="absolute inset-0 h-full w-full cursor-ew-resize opacity-0" />
  </div>
}
export function Num({ value, onChange, step = 0.1, min = 0, max = 20 }: any) {
  const [s, set] = useState(String(value ?? ''))
  useEffect(() => set(String(value ?? '')), [value])
  const commit = () => { const n = parseFloat(s); if (Number.isFinite(n) && n >= min && n <= max) { if (n !== value) onChange(n) } else set(String(value ?? '')) }
  return <input type="number" className="input" step={step} min={min} max={max} value={s}
    onChange={e => set(e.target.value)} onBlur={commit} onKeyDown={e => e.key === 'Enter' && commit()} />
}
