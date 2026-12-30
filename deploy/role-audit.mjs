// Role audit (E8 task 6): every staff page as guest, customer, employee and owner.
// Records where each lands and every 401/403 the API returned while the page loaded.
// Run from a folder with playwright installed (npm i playwright). Needs:
//   pages.txt  one staff path per line, "owner" after owner-only ones (from app/staffPages.tsx)
//   cust.tok / emp.tok / demo.tok  session tokens for a customer, an employee and the owner
// BASE=http://localhost:5199 node role-audit.mjs   — use a demo copy, never the live store.
import { chromium } from 'playwright'
import fs from 'fs'
const DIR = process.env.DIR || '.'
const BASE = process.env.BASE || 'http://localhost:5199'
const pages = fs.readFileSync(DIR + '/pages.txt', 'utf8').trim().split('\n').map(l => ({ path: l.split(' ')[0], owner: l.includes('owner') }))
const roles = { guest: null, customer: 'cust.tok', employee: 'emp.tok', owner: 'demo.tok' }
const b = await chromium.launch(); const out = []
for (const [role, tok] of Object.entries(roles)) {
  const c = await b.newContext({ viewport: { width: 1400, height: 900 } })
  if (tok) await c.addCookies([{ name: 's7_session', value: fs.readFileSync(`${DIR}/${tok}`, 'utf8').trim(), domain: 'localhost', path: '/' }])
  const p = await c.newPage()
  let denied = []; let errs = []
  p.on('response', r => { if ([401, 403].includes(r.status()) && r.url().includes('/api/')) denied.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`) })
  p.on('pageerror', e => errs.push(e.message))
  await p.goto(BASE + '/'); await p.waitForTimeout(1200)
  await p.locator('header').first().screenshot({ path: `${DIR}/role-header-${role}.png` })
  for (const pg of pages) {
    denied = []; errs = []
    await p.goto(BASE + pg.path); await p.waitForTimeout(1300)
    const url = new URL(p.url()).pathname
    const noAccess = await p.locator('text=/no tienes acceso/i').count() > 0
    out.push({ role, path: pg.path, owner: pg.owner, landed: url, noAccess, denied: [...new Set(denied)], errs })
  }
  await c.close()
}
await b.close()
fs.writeFileSync(DIR + '/roles.json', JSON.stringify(out, null, 1))
for (const r of out) {
  const expect = r.role === 'guest' ? 'login' : r.role === 'customer' ? 'blocked!' : r.role === 'employee' && r.owner ? 'blocked' : 'page'
  const got = r.landed.startsWith('/entrar') ? 'login' : r.noAccess ? 'blocked' : 'page'
  const okWhere = expect === 'blocked!' ? got === 'blocked' : expect === 'blocked' ? (got === 'blocked' || got === 'login') : got === expect
  const bad = !okWhere || (got === 'page' && r.denied.length) || r.errs.length
  if (bad) console.log(`${r.role.padEnd(8)} ${r.path.padEnd(22)} expected ${expect} got ${got} ${r.denied.join(', ')} ${r.errs.join(' | ').slice(0, 120)}`)
}
console.log('checked', out.length)
