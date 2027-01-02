// Staff area page map (E8 R1.3, R5): every staff page lives under /tienda with a Spanish path.
// `old` paths redirect here so bookmarks keep working. The section bar is built from this list.
import type { ReactElement } from 'react'
import Dashboard from '../pages/Dashboard'
import Inventory from '../pages/Inventory'
import Pos from '../pages/pos/Pos'
import Products from '../pages/products/Products'
import Repricing from '../pages/pricing/Repricing'
import Market from '../pages/market/Market'
import Unmatched from '../pages/catalog/Unmatched'
import Orders from '../pages/orders/Orders'
import Customers from '../pages/customers/Customers'
import StockCounts from '../pages/inventory/StockCounts'
import ImportCsv from '../pages/inventory/ImportCsv'
import Buylist from '../pages/buylist/Buylist'
import Reports from '../pages/reports/Reports'
import SystemPage from '../pages/system/SystemPage'
import ActivityLog from '../pages/system/ActivityLog'
import SalesHistory from '../pages/sales/SalesHistory'
import Shifts from '../pages/sales/Shifts'
import Catalog from '../pages/Catalog'
import Scanner from '../pages/Scanner'
import ScanIntake from '../pages/ScanIntake'
import Tournaments from '../pages/tournaments/TournamentsPage'
import StaffCalendar from '../pages/events/StaffCalendar'
import Settings from '../pages/Settings'
import StaffUsers from '../pages/StaffUsers'
import TallerInbox from '../pages/taller/TallerInbox'
import StaffLudoteca from '../pages/ludoteca/StaffLudoteca'
import Locations from '../pages/locations/Locations'
import PrivateRequests from '../pages/events/PrivateRequests'
import Help from '../pages/help/Help'

export type StaffGroup = 'inicio' | 'venta' | 'inventario' | 'juego' | 'admin'
export interface StaffPage { path: string; old?: string; label: string; icon: string; group: StaffGroup; owner?: boolean; element: ReactElement }

export const STAFF_GROUPS: { id: StaffGroup; label: string; icon: string }[] = [
  { id: 'venta', label: 'Venta', icon: '💰' },
  { id: 'inventario', label: 'Inventario', icon: '🗂️' },
  { id: 'juego', label: 'Eventos', icon: '🏆' },
  { id: 'admin', label: 'Administración', icon: '⚙️' },
]

export const STAFF_PAGES: StaffPage[] = [
  { path: '/tienda', label: 'Resumen', icon: '📊', group: 'inicio', element: <Dashboard /> },
  { path: '/tienda/ayuda', label: 'Ayuda', icon: '❓', group: 'inicio', element: <Help /> },
  { path: '/tienda/caja', old: '/sales', label: 'Caja', icon: '💰', group: 'venta', element: <Pos /> },
  { path: '/tienda/ventas', old: '/sales/history', label: 'Ventas', icon: '🧾', group: 'venta', element: <SalesHistory /> },
  { path: '/tienda/cortes', old: '/sales/shifts', label: 'Cortes', icon: '🗄️', group: 'venta', element: <Shifts /> },
  { path: '/tienda/pedidos', old: '/orders', label: 'Pedidos', icon: '📋', group: 'venta', element: <Orders /> },
  { path: '/tienda/taller', label: 'Taller 3D', icon: '🖨️', group: 'venta', element: <TallerInbox /> },
  { path: '/tienda/clientes', old: '/customers', label: 'Clientes', icon: '🧑', group: 'venta', element: <Customers /> },
  { path: '/tienda/compras', old: '/buylist', label: 'Compras', icon: '💸', group: 'venta', element: <Buylist /> },
  { path: '/tienda/cartas', old: '/inventory', label: 'Cartas sueltas', icon: '🃏', group: 'inventario', element: <Inventory /> },
  { path: '/tienda/productos', old: '/products', label: 'Productos', icon: '🎁', group: 'inventario', element: <Products /> },
  { path: '/tienda/repreciar', label: 'Repreciar', icon: '🏷️', group: 'inventario', element: <Repricing /> },
  { path: '/tienda/mercado', label: 'Mercado', icon: '📈', group: 'inventario', element: <Market /> },
  { path: '/tienda/ubicaciones', label: 'Ubicaciones', icon: '🗄️', group: 'inventario', element: <Locations /> },
  { path: '/tienda/conteos', old: '/inventory/counts', label: 'Conteos', icon: '🔢', group: 'inventario', element: <StockCounts /> },
  { path: '/tienda/importar', old: '/inventory/import', label: 'Importar', icon: '📥', group: 'inventario', element: <ImportCsv /> },
  { path: '/tienda/catalogo', old: '/catalog', label: 'Catálogo', icon: '📚', group: 'inventario', element: <Catalog /> },
  { path: '/tienda/escanear', old: '/scanner', label: 'Escanear', icon: '📷', group: 'inventario', element: <Scanner /> },
  { path: '/tienda/intake', old: '/scan-intake', label: 'Escanear lotes', icon: '📠', group: 'inventario', element: <ScanIntake /> },
  { path: '/tienda/eventos', label: 'Calendario', icon: '📅', group: 'juego', element: <StaffCalendar /> },
  { path: '/tienda/privados', label: 'Eventos privados', icon: '🎂', group: 'juego', element: <PrivateRequests /> },
  { path: '/tienda/ludoteca', label: 'Ludoteca', icon: '🎲', group: 'juego', element: <StaffLudoteca /> },
  { path: '/tienda/torneos', old: '/tournaments', label: 'Torneos', icon: '🏆', group: 'juego', element: <Tournaments /> },
  { path: '/tienda/reportes', old: '/reports', label: 'Reportes', icon: '📈', group: 'admin', owner: true, element: <Reports /> },
  { path: '/tienda/sistema', old: '/system', label: 'Sistema', icon: '🩺', group: 'admin', element: <SystemPage /> },
  { path: '/tienda/actividad', old: '/activity', label: 'Actividad', icon: '🕘', group: 'admin', owner: true, element: <ActivityLog /> },
  { path: '/tienda/emparejar', label: 'Emparejar TCGCSV', icon: '🔗', group: 'admin', owner: true, element: <Unmatched /> },
  { path: '/tienda/configuracion', old: '/settings', label: 'Configuración', icon: '⚙️', group: 'admin', owner: true, element: <Settings /> },
  { path: '/tienda/usuarios', old: '/usuarios', label: 'Usuarios', icon: '👥', group: 'admin', owner: true, element: <StaffUsers /> },
]
