// One session for staff and customers (E0 task 6b, E8 R3). The token is kept
// in localStorage under `s7_token` and attached to every API call.
import { createContext, useContext } from 'react'
import { api } from '../services/api'

export type Role = 'guest' | 'customer' | 'employee' | 'owner'
export interface Account { type: 'staff' | 'customer'; id: number; name: string; email: string; role: Exclude<Role, 'guest'> }
export interface SessionCtx {
  account: Account | null
  role: Role
  isStaff: boolean
  isOwner: boolean
  ready: boolean
  /** Store the token returned by login / register / set-password. */
  signIn: (token: string, account: Account) => void
  signOut: () => void
}

export const KEY = 's7_token'
const LEGACY = 'customer_token'

export function getToken(): string | null {
  const t = localStorage.getItem(KEY)
  if (t) return t
  const old = localStorage.getItem(LEGACY)  // shop sessions from before staff accounts
  if (old) { localStorage.setItem(KEY, old); localStorage.removeItem(LEGACY); localStorage.removeItem('customer_name') }
  return old
}

api.interceptors.request.use(cfg => {
  const t = getToken()
  if (t && !cfg.headers.Authorization) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

export const Ctx = createContext<SessionCtx>({
  account: null, role: 'guest', isStaff: false, isOwner: false, ready: false, signIn: () => {}, signOut: () => {},
})
export const useSession = () => useContext(Ctx)

/** Where to go after logging in: the page they came from, else POS for staff, shop for customers. */
export function homeFor(account: Account, from: string | null) {
  if (from && from.startsWith('/') && !from.startsWith('//')) return from
  return account.type === 'staff' ? '/sales' : '/shop'
}
