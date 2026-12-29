import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../services/api'
import { Ctx, LEGACY_KEYS, type Account, type Role, type SessionCtx } from './session'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    LEGACY_KEYS.forEach(k => localStorage.removeItem(k))
    api.get<Account>('/public/auth/me')
      .then(r => setAccount(r.data))
      .catch(() => setAccount(null))
      .finally(() => setReady(true))
  }, [])

  const signIn = useCallback((acc: Account) => { setAccount(acc); setReady(true) }, [])
  const signOut = useCallback(async () => {
    await api.post('/public/auth/logout').catch(() => {})
    setAccount(null)
  }, [])

  const value = useMemo<SessionCtx>(() => {
    const role: Role = account?.role ?? 'guest'
    return { account, role, isStaff: role === 'employee' || role === 'owner', isOwner: role === 'owner', ready, signIn, signOut }
  }, [account, ready, signIn, signOut])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
