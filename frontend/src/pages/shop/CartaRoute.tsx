// /carta/*: the number of path segments decides the page (E13): 0 games, 1 game, 2 set, 3+ a card (and finish).
import { useParams, useSearchParams } from 'react-router-dom'
import BrowseCards from './BrowseCards'
import ShopCard from './ShopCard'

export default function CartaRoute() {
  const rest = (useParams()['*'] ?? '').replace(/^\/+|\/+$/g, '')
  const [params] = useSearchParams()
  const parts = rest ? rest.split('/') : []
  if (parts.length >= 3 || (parts.length === 0 && params.get('id'))) return <ShopCard />
  return <BrowseCards parts={parts} />
}
