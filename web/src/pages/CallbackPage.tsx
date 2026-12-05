import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Gamepad2, Loader2, CheckCircle, AlertCircle } from 'lucide-react'
import { api } from '../lib/api'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function CallbackPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [status, setStatus] = useState<'loading' | 'success' | 'error'>('loading')
  const [error, setError] = useState<string | null>(null)
  
  useEffect(() => {
    const handleCallback = async () => {
      const code = searchParams.get('code')
      const state = searchParams.get('state')
      const error = searchParams.get('error')
      const errorDescription = searchParams.get('error_description')
      
      if (error) {
        setError(errorDescription || error)
        setStatus('error')
        return
      }
      
      if (!code || !state) {
        setError('Invalid callback parameters')
        setStatus('error')
        return
      }
      
      try {
        // Get stored PKCE verifier
        const pkce = sessionStorage.getItem('rommie_pkce')
        if (!pkce) {
          throw new Error('PKCE verifier not found. Please try logging in again.')
        }
        
        const { code_verifier } = JSON.parse(pkce)
        
        const response = await api.get('/auth/callback', {
          params: { code, state, code_verifier },
        })
        
        sessionStorage.removeItem('rommie_pkce')
        setStatus('success')
        
        // Redirect after short delay
        setTimeout(() => {
          navigate('/')
        }, 1500)
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Authentication failed')
        setStatus('error')
      }
    }
    
    handleCallback()
  }, [navigate, searchParams])
  
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-background to-muted/50">
      <div className="max-w-md w-full mx-4 p-8 rounded-xl border bg-card text-center">
        <div className="inline-flex items-center justify-center w-16 h-16 rounded-full mb-6">
          {status === 'loading' && (
            <div className="w-full h-full bg-primary/10">
              <LoadingSpinner size="lg" className="text-primary" />
            </div>
          )}
          {status === 'success' && (
            <div className="w-full h-full bg-green-100 text-green-600 flex items-center justify-center">
              <CheckCircle className="h-10 w-10" />
            </div>
          )}
          {status === 'error' && (
            <div className="w-full h-full bg-red-100 text-red-600 flex items-center justify-center">
              <AlertCircle className="h-10 w-10" />
            </div>
          )}
        </div>
        
        <h1 className="text-2xl font-bold mb-2">
          {status === 'loading' && 'Completing Sign In'}
          {status === 'success' && 'Welcome Back!'}
          {status === 'error' && 'Authentication Failed'}
        </h1>
        
        <p className="text-muted-foreground mb-6">
          {status === 'loading' && 'Please wait while we complete your sign in...'}
          {status === 'success' && 'Redirecting you to the dashboard...'}
          {status === 'error' && error}
        </p>
        
        {status === 'error' && (
          <button
            onClick={() => window.location.href = '/auth/login'}
            className="w-full px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium hover:bg-primary/90 transition-colors"
          >
            Try Again
          </button>
        )}
      </div>
    </div>
  )
}