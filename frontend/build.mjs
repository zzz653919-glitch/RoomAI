// Bundles the app with esbuild and compiles Tailwind v4 through its JS API.
import { createRequire } from 'node:module'
import fs from 'node:fs'
import path from 'node:path'
const require = createRequire(import.meta.url)
const esbuild = require('esbuild'), { compile } = require('tailwindcss')
fs.mkdirSync('dist', { recursive: true })
await esbuild.build({ entryPoints: ['src/main.tsx'], bundle: true, minify: true, outfile: 'dist/app.js', jsx: 'automatic', nodePaths: (process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean),
  define: { 'process.env.NODE_ENV': '"production"' }, logLevel: 'warning' })
const tw = path.dirname(require.resolve('tailwindcss/package.json'))
const compiler = await compile(fs.readFileSync('src/styles.css', 'utf8'), {
  loadStylesheet: async id => ({ base: tw, content: fs.readFileSync(path.join(tw, id === 'tailwindcss' ? 'index.css' : id), 'utf8') }),
})
const words = fs.readdirSync('src').filter(f => f.endsWith('.tsx')).flatMap(f => fs.readFileSync('src/' + f, 'utf8').split(/[\s"'`{}]+/))
fs.writeFileSync('dist/app.css', compiler.build(words))
fs.writeFileSync('dist/index.html', '<!doctype html><html lang="uz"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>INTERIA AI</title><link rel="stylesheet" href="/app.css"></head><body><div id="root"></div><script src="/app.js"></script></body></html>')
console.log('built')
