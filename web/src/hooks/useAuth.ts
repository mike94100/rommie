import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { authApi } from '../lib/api'

interface User {
  id: string
  email: string
  name: string | null
  avatar_url: string | null
  role: 'admin' | 'user'
}

interface AuthState {
  user: User | null
  session_id: string | null
  loading: boolean
  setAuth: (user: User | null, session_id: string | null) => void
  logout: () => Promise<void>
  checkAuth: () => Promise<void>
}

export const useAuth = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      session_id: null,
      loading: true,
      
      setAuth: (user, session_id) => {
        set({ user, session_id, loading: false })
      },
      
      logout: async () => {
        try {
          await authApi.post('/auth/logout')
        } catch {
          // Ignore errors
        }
        set({ user: null, session_id: null, loading: false })
      },
      
      checkAuth: async () => {
        try {
          const response = await authApi.get('/auth/me')
          set({ 
            user: response.data.user, 
            session_id: response.data.session_id, 
            loading: false 
          })
        } catch {
          set({ user: null, session_id: null, loading: false })
        }
      },
    }),
    {
      name: 'rommie-auth',
      partialize: (state) => ({ 
        user: state.user, 
        session_id: state.session_id 
      }),
    }
  )
)

// Initialize auth on app load
if (typeof window !== 'undefined') {
  useAuth.getState().checkAuth()
}