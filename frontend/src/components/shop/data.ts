// Types, constants and helpers for the Sector Seven online shop.
import { createContext, useContext } from 'react'

/** Explosion palette in the store's colours (instead of the rainbow default). */
export const S7_COLORS = ['#5d00ff', '#a27bff', '#22e6ff', '#ff2bd6', '#c4b5fd', '#ffffff']

export interface ShopGame { id: string; name: string; singles: number; products: number }
export interface ShopCategory { id: string; name: string; count: number }
export interface ShopEvent { id: number; name: string; game_id: string | null; format: string | null; status: string; kind?: string; max_players: number | null; entry_fee_cents: number; starts_at?: string }
export interface StoreInfo { display_name: string; tagline: string; address: string; hours: string; phone: string; whatsapp: string; instagram: string; maps_url: string }
export interface ShopItem {
  id: number; kind: 'card' | 'product'; name: string; image_url: string | null; price: number; price_cents: number
  available: number; game_id: string | null; card_id?: string; condition?: string; language?: string; is_foil?: boolean
  rarity?: string | null; product_type?: string
  // singles (E11): one tile per card + finish
  slug?: string | null; finish?: string; treatment?: string | null; base_name?: string; set_code?: string | null; set_name?: string | null
  conditions?: string[]; several_prices?: boolean
  by_condition?: { sku_id: number; condition: string; language: string; price: number; price_cents: number; available: number }[]
}
export interface MenuSet { set_id: string; slug: string | null; name: string; code: string; released_at: string; icon: string | null; badge: 'preventa' | 'nuevo' | null }
export interface ShopHome { newest_sets?: Record<string, MenuSet[]>; games: ShopGame[]; categories: ShopCategory[]; new_arrivals: ShopItem[]; events: ShopEvent[]; store: StoreInfo }

export const EMPTY: ShopHome = {
  games: [], categories: [], new_arrivals: [], events: [],
  store: { display_name: 'Sector Seven', tagline: '', address: '', hours: '', phone: '', whatsapp: '', instagram: '', maps_url: '' },
}

export const ShopDataContext = createContext<{ data: ShopHome; loaded: boolean }>({ data: EMPTY, loaded: false })
export const useShopData = () => useContext(ShopDataContext)

/** Per-game look on the shop: accent colour and a short code for the tile. */
export const GAME_STYLE: Record<string, { short: string; accent: string; blurb: string }> = {
  riftbound: { short: 'RIFT', accent: '#22e6ff', blurb: 'League of Legends TCG' },
  mtg: { short: 'MTG', accent: '#ff8a3d', blurb: 'Magic: The Gathering' },
  pokemon: { short: 'PKMN', accent: '#ffd23d', blurb: 'Pokémon TCG' },
  onepiece: { short: 'OP', accent: '#ff3d5a', blurb: 'One Piece Card Game' },
  lorcana: { short: 'LOR', accent: '#7aa7ff', blurb: 'Disney Lorcana' },
  yugioh: { short: 'YGO', accent: '#ffb02e', blurb: 'Yu-Gi-Oh!' },
  swu: { short: 'SWU', accent: '#5dff9b', blurb: 'Star Wars Unlimited' },
  fab: { short: 'FAB', accent: '#ff5d8f', blurb: 'Flesh and Blood' },
}
export const gameStyle = (id: string | null | undefined) =>
  GAME_STYLE[id ?? ''] ?? { short: (id ?? '?').slice(0, 4).toUpperCase(), accent: '#a27bff', blurb: '' }

export const CATEGORY_LABEL: Record<string, string> = {
  single: 'Singles', sealed: 'Sellado', board_game: 'Juegos de mesa', accessory: 'Accesorios', hobby: 'Pintura y hobby', printed_3d: 'Taller 3D',
}
export const CATEGORY_BLURB: Record<string, string> = {
  single: 'Cartas sueltas, revisadas una por una',
  sealed: 'Sobres, cajas, bundles y mazos',
  board_game: 'Para la mesa del viernes',
  accessory: 'Micas, tapetes, deck boxes y más',
  hobby: 'Pinturas, pinceles y modelismo',
  printed_3d: 'Insertos, organizadores y piezas impresas en 3D',
}

export const money = (n: number) =>
  n.toLocaleString('es-MX', { style: 'currency', currency: 'MXN', maximumFractionDigits: n % 1 ? 2 : 0 })

/** The shop cart stores cards and products under one SKU id; keep its old shape. */
export function toCartItem(item: ShopItem) {
  return {
    id: item.id, type: item.kind, name: item.name, image_url: item.image_url, price: item.price,
    max_qty: item.available, condition: item.condition,
  } as const
}

/** Header folders (E8): which folder each shop category lives in. New categories default to hobby. */
export type FolderId = 'tcg' | 'mesa' | 'hobby' | 'eventos'
export const FOLDER_OF: Record<string, FolderId> = { single: 'tcg', sealed: 'tcg', board_game: 'mesa', accessory: 'hobby', hobby: 'hobby', printed_3d: 'hobby' }
export const FOLDER_TITLE: Record<string, string> = { tcg: 'TCG', mesa: 'Juegos de mesa', hobby: 'Hobby y accesorios', eventos: 'Eventos' }
/** Where clicking a folder tab goes: its landing page with the folder's filter. */
export const FOLDER_HOME: Record<FolderId, string> = { tcg: '/catalogo?folder=tcg', mesa: '/juegos-de-mesa', hobby: '/catalogo?folder=hobby', eventos: '/eventos' }
export const folderCategories = (f: string) => Object.entries(FOLDER_OF).filter(([, v]) => v === f).map(([k]) => k)
