import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../../services/api'
import { EMPTY, ShopDataContext, type ShopHome } from './data.ts'

/** Loads /shop/home once for the whole shop (header, home page, footer). */
export function ShopDataProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState({ data: EMPTY, loaded: false })
  useEffect(() => {
    api.get<ShopHome>('/public/shop/home')
      .then(({ data }) => setState({ data, loaded: true }))
      .catch(() => setState(s => ({ ...s, loaded: true })))
  }, [])
  return <ShopDataContext.Provider value={state}>{children}</ShopDataContext.Provider>
}

