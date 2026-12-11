import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './hooks/useAuth'
import { LandingPage } from './pages/LandingPage'
import { SearchPage } from './pages/SearchPage'
import { GameDetailPage } from './pages/GameDetailPage'
import { LibraryPage } from './pages/LibraryPage'
import { RequestsPage } from './pages/RequestsPage'
import { RequestDetailPage } from './pages/RequestDetailPage'
import { DownloadsPage } from './pages/DownloadsPage'
import { SourcesPage } from './pages/SourcesPage'
import { SettingsPage } from './pages/SettingsPage'
import { LoginPage } from './pages/LoginPage'
import { LoadingSpinner } from './components/ui/LoadingSpinner'

function PrivateRoute({ children, adminOnly = false }: { children: React.ReactNode; adminOnly?: boolean }) {
  const { user, loading } = useAuth()
  
  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <LoadingSpinner size="lg" />
      </div>
    )
  }
  
  if (!user) {
    return <Navigate to="/login" replace />
  }
  
  if (adminOnly && user.role !== 'admin') {
    return <Navigate to="/" replace />
  }
  
  return <>{children}</>
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/search" element={
        <PrivateRoute><SearchPage /></PrivateRoute>
      } />
      <Route path="/game/:id" element={
        <PrivateRoute><GameDetailPage /></PrivateRoute>
      } />
      <Route path="/library" element={
        <PrivateRoute><LibraryPage /></PrivateRoute>
      } />
      <Route path="/requests" element={
        <PrivateRoute><RequestsPage /></PrivateRoute>
      } />
      <Route path="/requests/:id" element={
        <PrivateRoute><RequestDetailPage /></PrivateRoute>
      } />
      <Route path="/downloads" element={
        <PrivateRoute adminOnly><DownloadsPage /></PrivateRoute>
      } />
      <Route path="/sources" element={
        <PrivateRoute adminOnly><SourcesPage /></PrivateRoute>
      } />
      <Route path="/settings" element={
        <PrivateRoute adminOnly><SettingsPage /></PrivateRoute>
      } />
      {/* SPA login lives at /login; /auth/* is the backend API namespace. */}
      <Route path="/login" element={<LoginPage />} />
      {/* No SPA /auth/callback route: the OIDC redirect_uri points at the
          backend GET /auth/callback, which completes login server-side and
          redirects back to "/". A frontend route here would shadow it. */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export default App