import { useEffect, useState } from 'react'
import { Search, Filter, AlertCircle, ChevronLeft, ChevronRight } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { GameCard } from '../components/GameCard'
import { getApiErrorMessage } from '../lib/utils'

interface LibraryGame {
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
  media: Array<Record<string, unknown>>
  metadata_providers: Record<string, string>
  dat_name: string | null
  dat_source: string | null
}

interface LibraryResponse {
  total: number
  limit: number
  offset: number
  games: LibraryGame[]
}

const PAGE_SIZE = 24

const SORT_OPTIONS: Array<{ value: string; label: string }> = [
  { value: 'name', label: 'Sort by Name' },
  { value: 'console', label: 'Sort by Console' },
  { value: 'release_date', label: 'Sort by Release Date' },
  { value: 'file_size', label: 'Sort by File Size' },
]

function getCoverUrl(game: LibraryGame): string | null {
  for (const item of game.media ?? []) {
    const type = typeof item.type === 'string' ? item.type : ''
    const url = typeof item.url === 'string' ? item.url : ''
    if (url && (type === 'cover' || type.toLowerCase().includes('cover'))) {
      return url
    }
  }
  return null
}

export function LibraryPage() {
  const [searchInput, setSearchInput] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [consoleFilter, setConsoleFilter] = useState('')
  const [sort, setSort] = useState('name')
  const [offset, setOffset] = useState(0)

  // Debounce search query (mirrors SearchPage). Reset to the first page in
  // the same tick as the debounced value changes so a new search never
  // fetches with the previous page's offset first.
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput)
      setOffset(0)
    }, 300)
    return () => clearTimeout(timer)
  }, [searchInput])

  const { data: consoles } = useQuery<string[]>({
    queryKey: ['library-consoles'],
    queryFn: async (): Promise<string[]> => {
      const response = await api.get('/library/consoles')
      return response.data as string[]
    },
    staleTime: 5 * 60 * 1000,
  })

  const { data, isLoading, error, refetch } = useQuery<LibraryResponse, Error>({
    queryKey: ['library', consoleFilter, debouncedSearch, sort, offset],
    queryFn: async (): Promise<LibraryResponse> => {
      try {
        const params: Record<string, string | number> = {
          limit: PAGE_SIZE,
          offset,
          sort,
          order: 'asc',
        }
        if (consoleFilter) params.console = consoleFilter
        if (debouncedSearch.trim()) params.search = debouncedSearch.trim()
        const response = await api.get('/library', { params })
        return response.data as LibraryResponse
      } catch (err) {
        throw new Error(getApiErrorMessage(err, 'Failed to load library'))
      }
    },
    staleTime: 60 * 1000,
  })

  const handleSearchChange = (value: string) => {
    setSearchInput(value)
  }

  const handleConsoleChange = (value: string) => {
    setConsoleFilter(value)
    setOffset(0)
  }

  const handleSortChange = (value: string) => {
    setSort(value)
    setOffset(0)
  }

  const games = data?.games ?? []
  const total = data?.total ?? 0
  const limit = data?.limit ?? PAGE_SIZE
  const showingFrom = total === 0 ? 0 : offset + 1
  const showingTo = Math.min(offset + games.length, total)
  const hasPrev = offset > 0
  const hasNext = offset + limit < total

  return (
    <div className="max-w-7xl mx-auto">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">RomM Library</h1>
        <p className="text-muted-foreground">Browse your RomM game library</p>
      </div>

      <div className="rounded-xl border bg-card p-6 mb-6">
        <div className="flex flex-col sm:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              aria-label="Search library"
              value={searchInput}
              onChange={(e) => handleSearchChange(e.target.value)}
              placeholder="Search library..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div className="relative">
            <Filter className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <select
              aria-label="Filter library by console"
              value={consoleFilter}
              onChange={(e) => handleConsoleChange(e.target.value)}
              className="w-full sm:w-48 pl-10 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none"
            >
              <option value="">All Consoles</option>
              {(consoles ?? []).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <select
            aria-label="Sort library"
            value={sort}
            onChange={(e) => handleSortChange(e.target.value)}
            className="w-full sm:w-48 pl-3 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none"
          >
            {SORT_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="mb-6 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700 flex items-center gap-3">
          <AlertCircle className="h-5 w-5 flex-shrink-0" />
          <div>
            <p className="font-medium">Failed to load library</p>
            <p className="text-sm">{error.message}</p>
          </div>
          <button
            onClick={() => refetch()}
            className="ml-auto px-3 py-1 rounded text-sm bg-red-600 text-white hover:bg-red-700"
          >
            Retry
          </button>
        </div>
      )}

      {isLoading && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {[...Array(8)].map((_, i) => (
            <LibraryGameCardSkeleton key={i} />
          ))}
        </div>
      )}

      {!isLoading && !error && games.length === 0 && (
        <div className="text-center py-16">
          <h3 className="text-lg font-semibold mb-2">No games found</h3>
          <p className="text-muted-foreground">
            {debouncedSearch || consoleFilter
              ? 'No games match your current filters. Try clearing the search or console filter.'
              : 'Your RomM library is empty. Sync your library to see games here.'}
          </p>
        </div>
      )}

      {!isLoading && games.length > 0 && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {games.map((game) => (
              <GameCard
                key={game.id}
                game={{
                  id: game.id,
                  name: game.name,
                  console: game.console,
                  region: game.region,
                  cover_url: getCoverUrl(game),
                  metadata_providers: game.metadata_providers,
                  dat_name: game.dat_name,
                  dat_source: game.dat_source,
                }}
              />
            ))}
          </div>

          <div className="mt-6 flex flex-col sm:flex-row items-center justify-between gap-4">
            <p className="text-sm text-muted-foreground">
              Showing {showingFrom}–{showingTo} of {total}
            </p>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setOffset((prev) => Math.max(0, prev - limit))}
                disabled={!hasPrev}
                className="px-3 py-2 rounded-lg border border-input bg-background font-medium flex items-center gap-1 disabled:opacity-50 disabled:cursor-not-allowed hover:bg-accent transition-colors"
              >
                <ChevronLeft className="h-4 w-4" />
                Previous
              </button>
              <button
                onClick={() => setOffset((prev) => prev + limit)}
                disabled={!hasNext}
                className="px-3 py-2 rounded-lg border border-input bg-background font-medium flex items-center gap-1 disabled:opacity-50 disabled:cursor-not-allowed hover:bg-accent transition-colors"
              >
                Next
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function LibraryGameCardSkeleton() {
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
