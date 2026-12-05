import { useParams, Link } from 'react-router-dom'
import { Gamepad2, Globe, Hash, Calendar, Users, Tag, ExternalLink } from 'lucide-react'
import { cn, formatBytes, formatDate } from '../lib/utils'
import { api } from '../lib/api'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function GameDetailPage() {
  const { id } = useParams()
  // TODO: Implement game detail fetching
  // const { data: game } = useQuery({ queryKey: ['game', id], queryFn: () => api.get(`/games/${id}`) })
  
  return (
    <div className="max-w-4xl mx-auto">
      <div className="mb-8">
        <Link to="/search" className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4">
          <Gamepad2 className="h-4 w-4" />
          Back to Search
        </Link>
        <h1 className="text-3xl font-bold">Game Detail</h1>
        <p className="text-muted-foreground">Game ID: {id}</p>
      </div>
      
      <div className="grid lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-6">
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4">Information</h2>
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <dt className="text-muted-foreground">Console</dt>
              <dd className="font-medium">-</dd>
              <dt className="text-muted-foreground">Region</dt>
              <dd className="font-medium">-</dd>
              <dt className="text-muted-foreground">Developer</dt>
              <dd className="font-medium">-</dd>
              <dt className="text-muted-foreground">Publisher</dt>
              <dd className="font-medium">-</dd>
              <dt className="text-muted-foreground">Release Date</dt>
              <dd className="font-medium">-</dd>
              <dt className="text-muted-foreground">Players</dt>
              <dd className="font-medium">-</dd>
            </dl>
          </div>
          
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4">Hashes</h2>
            <div className="space-y-2 font-mono text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">CRC32</span>
                <code>-</code>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">MD5</span>
                <code>-</code>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">SHA-1</span>
                <code>-</code>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">SHA-256</span>
                <code>-</code>
              </div>
            </div>
          </div>
          
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4">Metadata Providers</h2>
            <div className="flex flex-wrap gap-2">
              <span className="px-2 py-1 rounded bg-muted text-xs">No providers linked</span>
            </div>
          </div>
        </div>
        
        <div className="space-y-6">
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4">Actions</h2>
            <div className="flex flex-wrap gap-3">
              <button className="px-4 py-2 rounded-lg bg-primary text-primary-foreground font-medium">
                Request Download
              </button>
              <button className="px-4 py-2 rounded-lg border border-input bg-background font-medium">
                Direct Download (Admin)
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}