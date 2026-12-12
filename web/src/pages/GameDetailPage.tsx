import { useEffect, useRef, useState } from 'react'
import { useParams, Link, useNavigate } from 'react-router-dom'
import {
  Gamepad2, Globe, Hash, Calendar, Users, Tag, ExternalLink,
  Download, Copy, AlertCircle, Info, Sprout
} from 'lucide-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { cn, formatBytes, formatDate, getApiErrorMessage } from '../lib/utils'
import { api } from '../lib/api'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'
import { MetadataProviderLinks } from '../components/MetadataProviderLinks'
import { useAuth } from '../hooks/useAuth'
import {
  HashComparison,
  SeedAttemptBadge,
  type SeedAttempt,
} from '../components/SeedAttempts'

interface GameDetail {
  id: string
  name: string
  console: string
  region: string | null
  developer: string | null
  publisher: string | null
  release_date: string | null
  genre: string[]
  players: number | null
  description: string | null
  hashes: Record<string, string | null>
  file_size: number
  file_path: string
  media: Array<{ type: string; url: string; width?: number; height?: number }>
  metadata_providers: Record<string, string>
  dat_name: string | null
  dat_source: string | null
  last_synced: string | null
}

export function GameDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const user = useAuth((state) => state.user)
  const isAdmin = user?.role === 'admin'
  const [seedAttemptId, setSeedAttemptId] = useState<string | null>(null)
  const seedPollDeadlineRef = useRef<number | null>(null)

  // Navigating to another game must not carry over the previous game's
  // seed attempt (id, panel, or poll deadline).
  useEffect(() => {
    setSeedAttemptId(null)
    seedPollDeadlineRef.current = null
  }, [id])

  const { data: game, isLoading, error, refetch } = useQuery<GameDetail, Error>({
    queryKey: ['game', id],
    queryFn: async (): Promise<GameDetail> => {
      try {
        const response = await api.get(`/games/${id}`)
        return response.data as GameDetail
      } catch (err) {
        throw new Error(getApiErrorMessage(err, 'Failed to fetch game'))
      }
    },
    enabled: !!id,
    staleTime: 10 * 60 * 1000, // 10 minutes
  })

  const { data: seedAttempt, error: seedAttemptError } = useQuery<SeedAttempt, Error>({
    queryKey: ['seed-attempt', seedAttemptId],
    queryFn: async (): Promise<SeedAttempt> => {
      const response = await api.get(`/admin/seed-attempts/${seedAttemptId}`)
      return response.data as SeedAttempt
    },
    enabled: !!seedAttemptId && isAdmin,
    staleTime: 0,
    // Poll while checking, but stop after ~10 minutes from the start so a
    // stuck attempt doesn't poll forever.
    refetchInterval: (query) => {
      if (query.state.data?.state !== 'checking') return false
      const deadline = seedPollDeadlineRef.current
      if (deadline !== null && Date.now() > deadline) return false
      return 3000
    },
  })

  const requestDownloadMutation = useMutation({
    mutationFn: async () => {
      if (!game) throw new Error('Game not loaded')
      const gameHashes = Object.fromEntries(
        Object.entries(game.hashes).filter(
          (entry): entry is [string, string] =>
            typeof entry[1] === 'string' && entry[1].trim() !== '',
        ),
      )
      const response = await api.post('/requests', {
        game_id: game.id,
        game_name: game.name,
        game_console: game.console,
        game_hashes: gameHashes,
        priority: 5,
      })
      return response.data
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['requests'] })
      navigate('/requests')
    },
  })

  const seedMutation = useMutation({
    mutationFn: async () => {
      if (!game) throw new Error('Game not loaded')
      const response = await api.post('/admin/seed-attempts', { game_id: game.id })
      return response.data as SeedAttempt
    },
    onSuccess: (attempt) => {
      setSeedAttemptId(attempt.id)
      seedPollDeadlineRef.current = Date.now() + 10 * 60 * 1000
      void queryClient.invalidateQueries({ queryKey: ['seed-attempts'] })
    },
  })

  const copyToClipboard = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
    } catch (err) {
      console.error('Failed to copy:', err)
    }
  }

  const handleRefetch = () => {
    refetch()
  }

  if (isLoading) {
    return (
      <div className="max-w-4xl mx-auto">
        <div className="mb-8">
          <Link to="/search" className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4">
            <Gamepad2 className="h-4 w-4" />
            Back to Search
          </Link>
          <LoadingSpinner size="lg" />
        </div>
        <div className="grid lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2 space-y-6">
            <GameDetailSkeleton />
            <GameDetailSkeleton />
            <GameDetailSkeleton />
          </div>
          <div className="space-y-6">
            <GameDetailSkeleton />
          </div>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="max-w-4xl mx-auto text-center py-16">
        <AlertCircle className="h-12 w-12 text-red-500 mx-auto mb-4" />
        <h2 className="text-2xl font-bold mb-2">Failed to load game</h2>
        <p className="text-muted-foreground mb-6">{(error as Error).message}</p>
        <button 
          onClick={handleRefetch}
          className="px-4 py-2 rounded-lg bg-primary text-primary-foreground"
        >
          Retry
        </button>
      </div>
    )
  }

  if (!game) {
    return (
      <div className="max-w-4xl mx-auto text-center py-16">
        <AlertCircle className="h-12 w-12 text-red-500 mx-auto mb-4" />
        <h2 className="text-2xl font-bold mb-2">Game not found</h2>
        <p className="text-muted-foreground mb-6">The requested game could not be found.</p>
        <Link to="/search" className="px-4 py-2 rounded-lg bg-primary text-primary-foreground inline-block">
          Back to Search
        </Link>
      </div>
    )
  }

  const coverImage = game.media.find(m => m.type === 'cover')?.url
  const screenshots = game.media.filter(m => m.type === 'screenshot').map(m => m.url)

  return (
    <div className="max-w-4xl mx-auto">
      <div className="mb-8">
        <Link to="/search" className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4">
          <Gamepad2 className="h-4 w-4" />
          Back to Search
        </Link>
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold">{game.name}</h1>
            <p className="text-muted-foreground mt-1">{game.console} • {game.region || 'Unknown region'}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {game.dat_source && (
              <span className={cn(
                'inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium',
                game.dat_source === 'redump' ? 'bg-red-100 text-red-700' :
                game.dat_source === 'tosec' ? 'bg-yellow-100 text-yellow-700' :
                'bg-blue-100 text-blue-700'
              )}>
                <Hash className="h-3 w-3" />
                {game.dat_source === 'redump' ? 'Redump' : game.dat_source === 'tosec' ? 'TOSEC' : 'No-Intro'}
                {game.dat_name && <span className="ml-1 font-mono">{game.dat_name}</span>}
              </span>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
          <AlertCircle className="h-5 w-5 flex-shrink-0" />
          <div>
            <p className="font-medium">Failed to load some data</p>
            <p className="text-sm">{(error as Error).message}</p>
          </div>
          <button onClick={handleRefetch} className="ml-auto px-3 py-1 rounded text-sm bg-red-600 text-white hover:bg-red-700">
            Retry
          </button>
        </div>
      )}

      <div className="grid lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-6">
          {/* Cover Art & Screenshots */}
          <div className="rounded-xl border bg-card overflow-hidden">
            {coverImage ? (
              <img
                src={coverImage}
                alt={`${game.name} cover`}
                className="w-full aspect-[4/3] object-cover"
              />
            ) : (
              <div className="w-full aspect-[4/3] bg-muted flex items-center justify-center text-muted-foreground">
                <Gamepad2 className="h-16 w-16" />
              </div>
            )}
            {screenshots.length > 0 && (
              <div className="p-4 border-t">
                <h3 className="text-sm font-semibold mb-2">Screenshots</h3>
                <div className="flex gap-2 overflow-x-auto pb-2">
                  {screenshots.map((url, i) => (
                    <img
                      key={i}
                      src={url}
                      alt={`${game.name} screenshot ${i + 1}`}
                      className="h-32 w-auto rounded object-cover cursor-pointer hover:opacity-80 transition-opacity"
                    />
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Basic Information */}
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <Globe className="h-5 w-5 text-primary" />
              Information
            </h2>
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
              <InfoRow label="Console" value={game.console} icon={Gamepad2} />
              <InfoRow label="Region" value={game.region || 'Unknown'} icon={Globe} />
              <InfoRow label="Developer" value={game.developer || 'Unknown'} icon={Users} />
              <InfoRow label="Publisher" value={game.publisher || 'Unknown'} icon={Users} />
              <InfoRow label="Release Date" value={game.release_date ? formatDate(game.release_date) : 'Unknown'} icon={Calendar} />
              <InfoRow label="Players" value={game.players ? `${game.players}` : 'Unknown'} icon={Users} />
              <InfoRow label="Genres" value={game.genre.length > 0 ? game.genre.join(', ') : 'Unknown'} icon={Tag} />
              <InfoRow label="File Size" value={formatBytes(game.file_size)} icon={Hash} />
              <InfoRow label="File Path" value={game.file_path} icon={Hash} />
              <InfoRow label="Last Synced" value={game.last_synced ? formatDate(game.last_synced) : 'Never'} icon={Calendar} />
            </dl>
          </div>

          {/* Description */}
          {game.description && (
            <div className="rounded-xl border bg-card p-6">
              <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
                <Info className="h-5 w-5 text-primary" />
                Description
              </h2>
              <p className="text-muted-foreground whitespace-pre-wrap">{game.description}</p>
            </div>
          )}

          {/* Hashes */}
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <Hash className="h-5 w-5 text-primary" />
              File Hashes
              <span className="text-xs text-muted-foreground ml-auto">Click to copy</span>
            </h2>
            <div className="space-y-3 font-mono text-sm">
              <HashRow 
                label="CRC32" 
                value={game.hashes.crc32 || 'N/A'} 
                onCopy={copyToClipboard}
              />
              <HashRow 
                label="MD5" 
                value={game.hashes.md5 || 'N/A'} 
                onCopy={copyToClipboard}
              />
              <HashRow 
                label="SHA-1" 
                value={game.hashes.sha1 || 'N/A'} 
                onCopy={copyToClipboard}
              />
              <HashRow 
                label="SHA-256" 
                value={game.hashes.sha256 || 'N/A'} 
                onCopy={copyToClipboard}
              />
            </div>
          </div>

          {/* Metadata Providers */}
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <ExternalLink className="h-5 w-5 text-primary" />
              Metadata Providers
            </h2>
            <MetadataProviderLinks 
              providers={game.metadata_providers} 
              variant="cards"
              maxVisible={8}
            />
          </div>
        </div>

        {/* Sidebar - Actions & Details */}
        <div className="space-y-6">
          {/* Quick Actions */}
          <div className="rounded-xl border bg-card p-6 sticky top-24">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <Download className="h-5 w-5 text-primary" />
              Actions
            </h2>
            <div className="flex flex-col gap-3">
              <button
                onClick={() => requestDownloadMutation.mutate()}
                disabled={requestDownloadMutation.isPending}
                className="px-4 py-3 rounded-lg bg-primary text-primary-foreground font-medium flex items-center justify-center gap-2 hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                <Download className="h-5 w-5" />
                {requestDownloadMutation.isPending ? 'Requesting...' : 'Request Download'}
              </button>
              {isAdmin && (
                <button
                  onClick={() => seedMutation.mutate()}
                  disabled={seedMutation.isPending || seedAttempt?.state === 'checking'}
                  className="px-4 py-3 rounded-lg border border-input bg-background font-medium flex items-center justify-center gap-2 hover:bg-accent disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  <Sprout className="h-5 w-5" />
                  {seedMutation.isPending ? 'Starting...' : 'Seed from Minerva'}
                </button>
              )}
              {requestDownloadMutation.error && (
                <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-start gap-2">
                  <AlertCircle className="h-5 w-5 flex-shrink-0" />
                  <p className="text-sm">
                    {getApiErrorMessage(
                      requestDownloadMutation.error,
                      'Failed to create download request',
                    )}
                  </p>
                </div>
              )}
              {seedMutation.error && (
                <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-start gap-2">
                  <AlertCircle className="h-5 w-5 flex-shrink-0" />
                  <p className="text-sm">
                    {getApiErrorMessage(seedMutation.error, 'Failed to start seed attempt')}
                  </p>
                </div>
              )}
              {seedAttempt && (
                <div className="rounded-lg border bg-muted/50 p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">Seed attempt</span>
                    <SeedAttemptBadge state={seedAttempt.state} />
                  </div>
                  {seedAttempt.state === 'checking' && (
                    <p className="text-sm text-muted-foreground">
                      Checking the library file against the Minerva torrent…
                    </p>
                  )}
                  {seedAttempt.state === 'mismatched' && (
                    <p className="text-sm text-muted-foreground">
                      Hashes differ — review the attempt on the Downloads page.
                    </p>
                  )}
                  {seedAttempt.error_message && (
                    <p className="text-sm text-red-600">{seedAttempt.error_message}</p>
                  )}
                </div>
              )}
              {seedAttemptError && (
                <p className="text-sm text-red-600">
                  {getApiErrorMessage(seedAttemptError, 'Failed to load seed attempt')}
                </p>
              )}
              {seedAttempt?.state === 'mismatched' && (
                <HashComparison
                  expected={seedAttempt.expected_hashes}
                  actual={seedAttempt.actual_hashes}
                />
              )}
            </div>
          </div>

          {/* Technical Details */}
          <div className="rounded-xl border bg-card p-6 sticky top-24" style={{ top: '24rem' }}>
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <Hash className="h-5 w-5 text-primary" />
              Technical Details
            </h2>
            <dl className="space-y-3 text-sm">
              <div className="flex justify-between">
                <dt className="text-muted-foreground">ROM ID</dt>
                <dd className="font-mono font-medium">{game.id}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted-foreground">DAT Name</dt>
                <dd className="font-mono">{game.dat_name || 'N/A'}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted-foreground">DAT Source</dt>
                <dd className={cn(
                  'font-medium capitalize',
                  game.dat_source === 'redump' ? 'text-red-600' :
                  game.dat_source === 'tosec' ? 'text-yellow-600' :
                  game.dat_source === 'no-intro' ? 'text-blue-600' :
                  'text-muted-foreground'
                )}>
                  {game.dat_source || 'Unknown'}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-muted-foreground">Matched By</dt>
                <dd className="font-medium capitalize">{/* Would come from search result */}</dd>
              </div>
            </dl>
          </div>
        </div>
      </div>
    </div>
  )
}

function InfoRow({ label, value, icon: Icon }: { label: string; value: string; icon: React.ComponentType<{ className?: string }> }) {
  return (
    <div className="flex flex-col sm:flex-row gap-2">
      <dt className="flex items-center gap-1 text-muted-foreground sm:w-24 sm:flex-shrink-0">
        <Icon className="h-4 w-4" />
        {label}
      </dt>
      <dd className="font-medium truncate">{value}</dd>
    </div>
  )
}

function HashRow({ label, value, onCopy }: { label: string; value: string; onCopy: (text: string) => void }) {
  const isValid = value !== 'N/A' && value.length > 0
  
  return (
    <div className="flex items-center justify-between p-3 rounded-lg bg-muted/50">
      <div className="flex items-center gap-3 min-w-0">
        <span className="text-muted-foreground font-medium w-20">{label}</span>
        <code className={cn(
          'font-mono text-sm break-all max-w-[300px]',
          isValid ? 'text-foreground' : 'text-muted-foreground'
        )}>
          {value}
        </code>
      </div>
      {isValid && (
        <button
          onClick={() => onCopy(value)}
          className="p-2 rounded hover:bg-muted transition-colors"
          title={`Copy ${label}`}
        >
          <Copy className="h-4 w-4 text-muted-foreground hover:text-foreground" />
        </button>
      )}
    </div>
  )
}

function GameDetailSkeleton() {
  return (
    <div className="rounded-xl border bg-card p-6 animate-pulse space-y-4">
      <div className="h-6 bg-muted rounded w-1/3" />
      <div className="grid grid-cols-2 gap-4">
        <div className="h-4 bg-muted rounded" />
        <div className="h-4 bg-muted rounded" />
        <div className="h-4 bg-muted rounded" />
        <div className="h-4 bg-muted rounded" />
      </div>
      <div className="h-4 bg-muted rounded w-1/2" />
    </div>
  )
}