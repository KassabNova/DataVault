// One session for staff and customers (E0 tasks 6b and 7). The server keeps
// the session in an HttpOnly cookie, so no token lives in JavaScript.
import { createContext, useContext } from 'react'

export type Role = 'guest' | 'customer' | 'employee' | 'owner'
export interface Account { type: 'staff' | 'customer'; id: number; name: string; email: string; role: Exclude<Role, 'guest'> }
export interface SessionCtx {
  account: Account | null
  role: Role
  isStaff: boolean
  isOwner: boolean
  ready: boolean
  /** Call with the account returned by login / register / set-password (the cookie is already set). */
  signIn: (account: Account) => void
  signOut: () => Promise<void>
}

/** Tokens the site stored before the cookie session; removed on load. */
export const LEGACY_KEYS = ['s7_token', 'customer_token', 'customer_name']

export const Ctx = createContext<SessionCtx>({
  account: null, role: 'guest', isStaff: false, isOwner: false, ready: false, signIn: () => {}, signOut: async () => {},
})
export const useSession = () => useContext(Ctx)

/** Where to go after logging in: the page they came from, else POS for staff, shop for customers. */
export function homeFor(account: Account, from: string | null) {
  if (from && from.startsWith('/') && !from.startsWith('//')) return from
  return account.type === 'staff' ? '/tienda/caja' : '/'
}
