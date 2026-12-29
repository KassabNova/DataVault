import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../services/api'
import { Ctx, KEY, getToken, type Account, type Role, type SessionCtx } from './session'

export function SessionProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null)
  const [ready, setReady] = useState(() => !getToken())

  useEffect(() => {
    if (!getToken()) return
    api.get<Account>('/auth/me')
      .then(r => setAccount(r.data))
      .catch(() => localStorage.removeItem(KEY))
      .finally(() => setReady(true))
  }, [])

  const signIn = useCallback((token: string, acc: Account) => { localStorage.setItem(KEY, token); setAccount(acc); setReady(true) }, [])
  const signOut = useCallback(() => { localStorage.removeItem(KEY); setAccount(null) }, [])

  const value = useMemo<SessionCtx>(() => {
    const role: Role = account?.role ?? 'guest'
    return { account, role, isStaff: role === 'employee' || role === 'owner', isOwner: role === 'owner', ready, signIn, signOut }
  }, [account, ready, signIn, signOut])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

