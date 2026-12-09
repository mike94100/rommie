import axios from 'axios'

const apiBaseUrl: string = import.meta.env.VITE_API_URL || '/api'

/**
 * Derive the origin base (no `/api` suffix) used for the backend's `/auth/*`
 * routes, which are mounted outside the `/api` prefix. Examples:
 *   '/api'                        -> ''
 *   'http://localhost:8000'       -> 'http://localhost:8000'
 *   'http://localhost:8000/api'   -> 'http://localhost:8000'
 */
export function deriveOriginBase(url: string): string {
  return url.replace(/\/api\/?$/, '')
}

export const originBaseUrl = deriveOriginBase(apiBaseUrl)

export const api = axios.create({
  baseURL: apiBaseUrl,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

/** Client for backend routes mounted at the origin (e.g. `/auth/*`), not under `/api`. */
export const authApi = axios.create({
  baseURL: originBaseUrl,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Response interceptor for error handling. Only the main client redirects on
// 401: auth probes (e.g. /auth/me during startup) must fail soft so the app
// can render its own logged-out state instead of looping through /auth/login.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('rommie-auth')
      if (!window.location.pathname.startsWith('/auth/')) {
        window.location.href = '/auth/login'
      }
    }
    return Promise.reject(error)
  }
)

export default api
