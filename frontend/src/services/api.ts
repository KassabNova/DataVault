import axios from 'axios'

// Same origin as the site, so the HttpOnly session cookie goes with every call.
export const api = axios.create({ baseURL: '/api/v1', withCredentials: true })

// A staff page whose session expired: send the person to the login page and back.
api.interceptors.response.use(undefined, error => {
  const url: string = error.config?.url ?? ''
  const here = window.location.pathname
  if (error.response?.status === 401 && !url.startsWith('/public/') && here !== '/' && here !== '/entrar' && !['/shop', '/catalogo', '/carta', '/producto', '/carrito', '/mis-pedidos', '/cuenta', '/visitanos', '/aviso-de-privacidad', '/terminos', '/apartados', '/taller', '/juegos-de-mesa', '/ludoteca'].some(p => here.startsWith(p)) && !here.startsWith('/contrasena') && !here.startsWith('/eventos') && !here.startsWith('/baja') && !here.startsWith('/verificar')) {
    window.location.assign(`/entrar?from=${encodeURIComponent(here + window.location.search)}`)
  }
  return Promise.reject(error)
})
