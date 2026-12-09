import { useState, useEffect } from 'react'
import { Search, Filter, Loader2, Sparkles } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { GameCard } from '../components/GameCard'

interface UnifiedSearchResult {
  source: string
  confidence: 'exact' | 'high' | 'medium' | 'low'
  matched_by: 'hash' | 'name+console' | 'name' | 'fuzzy'
  game: {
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
    file_size: number | null
    cover_url: string | null
    screenshots: string[]
    metadata_providers: Record<string, string>
    dat_name: string | null
    dat_source: string | null
  }
  metadata_providers: Record<string, string>
}

interface SearchResponse {
  query: string
  console: string | null
  total: number
  limit: number
  offset: number
  results: UnifiedSearchResult[]
}

export function SearchPage() {
  const [query, setQuery] = useState('')
  const [consoleFilter, setConsoleFilter] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [consoles, setConsoles] = useState<string[]>([])
  const [showAdvanced, setShowAdvanced] = useState(false)

  // Debounce search query
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(query)
    }, 300)
    return () => clearTimeout(timer)
  }, [query])

  // Fetch consoles for filter dropdown
  useEffect(() => {
    api.get('/library/consoles').then(res => setConsoles(res.data)).catch(console.error)
  }, [])

  // Use TanStack Query for search
  const { data: searchData, isLoading, error, refetch } = useQuery({
    queryKey: ['search', debouncedQuery, consoleFilter],
    queryFn: async () => {
      if (!debouncedQuery.trim()) return null
      const params = new URLSearchParams({ q: debouncedQuery })
      if (consoleFilter) params.append('console', consoleFilter)
      const response = await api.get(`/search?${params.toString()}`)
      return response.data as SearchResponse
    },
    enabled: debouncedQuery.trim().length > 0,
    staleTime: 5 * 60 * 1000, // 5 minutes
  })

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault()
    refetch()
  }

  const results = searchData?.results || []
  const total = searchData?.total || 0

  return (
    <div className="max-w-4xl mx-auto">
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-2">
          <Sparkles className="h-6 w-6 text-primary" />
          <h1 className="text-3xl font-bold">Search Games</h1>
        </div>
        <p className="text-muted-foreground">Search across RomM library, Playmatch, and Hasheous with unified results</p>
      </div>
      
      <form onSubmit={handleSearch} className="mb-8">
        <div className="flex flex-col sm:flex-row gap-4 mb-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search for games (e.g., 'Zelda', 'Super Mario', 'Final Fantasy')..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
              autoFocus
            />
          </div>
          <div className="relative">
            <Filter className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <select
              value={consoleFilter}
              onChange={(e) => setConsoleFilter(e.target.value)}
              className="w-full sm:w-48 pl-10 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none"
            >
              <option value="">All Consoles</option>
              {consoles.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={isLoading || !debouncedQuery.trim()}
            className="px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
          >
            {isLoading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Search className="h-5 w-5" />}
            Search
          </button>
        </div>

        <div className="flex items-center gap-4 text-sm text-muted-foreground">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={showAdvanced}
              onChange={(e) => setShowAdvanced(e.target.checked)}
              className="rounded border-input"
            />
            Show advanced filters
          </label>
          {debouncedQuery && (
            <span className="flex items-center gap-1">
              <Sparkles className="h-4 w-4" />
              Searching across RomM, Playmatch & Hasheous
            </span>
          )}
        </div>
      </form>
      
      {error && (
        <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700">
          Search failed: {error.message}
        </div>
      )}
      
      {results.length > 0 && (
        <div className="mb-6 flex items-center justify-between">
          <p className="text-sm text-muted-foreground">
            Found <strong>{total}</strong> result{total !== 1 ? 's' : ''}
            {debouncedQuery && ` for "${debouncedQuery}"`}
            {consoleFilter && ` on ${consoleFilter}`}
          </p>
        </div>
      )}
      
      {results.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {results.map((result) => (
            <GameCard
              key={`${result.source}-${result.game.id}`}
              game={result.game}
              variant="detailed"
              showRequestButton={true}
              showDownloadButton={false}
            />
          ))}
        </div>
      )}
      
      {results.length === 0 && !isLoading && debouncedQuery && (
        <div className="text-center py-16">
          <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-muted mb-6">
            <Search className="h-12 w-12 opacity-50" />
          </div>
          <h3 className="text-lg font-semibold mb-2">No games found</h3>
          <p className="text-muted-foreground mb-6">
            No results for <strong>"{debouncedQuery}"</strong>{consoleFilter && ` on ${consoleFilter}`}
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-3 text-sm text-muted-foreground">
            <span>Try:</span>
            <ul className="flex flex-col sm:flex-row gap-2 list-disc list-inside">
              <li>Checking spelling</li>
              <li>Using broader terms</li>
              <li>Removing console filter</li>
              <li>Searching by partial name</li>
            </ul>
          </div>
        </div>
      )}
      
      {isLoading && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {[...Array(8)].map((_, i) => (
            <GameCardSkeleton key={i} />
          ))}
        </div>
      )}
    </div>
  )
}

function GameCardSkeleton() {
  return (
    <div className="rounded-xl border bg-card overflow-hidden animate-pulse">
      <div className="aspect-[4/3] bg-muted" />
      <div className="p-4 space-y-3">
        <div className="h-4 bg-muted rounded w-3/4" />
        <div className="h-4 bg-muted rounded w-1/2" />
        <div className="h-4 bg-muted rounded w-1/4" />
      </div>
    </div>
  )
}