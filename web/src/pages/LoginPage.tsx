import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Gamepad2, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function LoginPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  
  useEffect(() => {
    const initLogin = async () => {
      try {
        const response = await api.get('/auth/login')
        // Redirect to OIDC provider
        window.location.href = response.data.authorization_url
      } catch (err) {
        setError('Failed to initiate login. Please check your configuration.')
        setLoading(false)
      }
    }
    
    initLogin()
  }, [])
  
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-background to-muted/50">
        <div className="text-center">
          <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-primary/10 mb-6">
            <Gamepad2 className="h-10 w-10 text-primary" />
          </div>
          <h1 className="text-3xl font-bold mb-2">Rommie</h1>
          <p className="text-muted-foreground mb-8">Redirecting to authentication provider...</p>
          <LoadingSpinner size="lg" />
        </div>
      </div>
    )
  }
  
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-background to-muted/50">
      <div className="max-w-md w-full mx-4 p-8 rounded-xl border bg-card">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-full bg-primary/10 mb-4">
            <Gamepad2 className="h-8 w-8 text-primary" />
          </div>
          <h1 className="text-2xl font-bold">Sign In</h1>
          <p className="text-muted-foreground mt-2">Continue with your identity provider</p>
        </div>
        
        {error && (
          <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">
            {error}
          </div>
        )}
        
        <button
          onClick={() => window.location.reload()}
          className="w-full px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium flex items-center justify-center gap-2 hover:bg-primary/90 transition-colors"
        >
          <Loader2 className="h-5 w-5" />
          Retry Login
        </button>
        
        <p className="mt-6 text-center text-sm text-muted-foreground">
          If you continue to have issues, please contact your administrator.
        </p>
      </div>
    </div>
  )
}