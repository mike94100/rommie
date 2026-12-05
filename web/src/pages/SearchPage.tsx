import { useState } from 'react'
import { Search, Filter, Loader2 } from 'lucide-react'
import { cn } from '../lib/utils'
import { api } from '../lib/api'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

interface Game {
  id: string
  name: string
  console: string
  region: string | null
  cover_url: string | null
}

export function SearchPage() {
  const [query, setQuery] = useState('')
  const [consoleFilter, setConsoleFilter] = useState('')
  const [results, setResults] = useState<Game[]>([])
  const [loading, setLoading] = useState(false)
  const [consoles, setConsoles] = useState<string[]>([])
  
  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!query.trim()) return
    
    setLoading(true)
    try {
      const params = new URLSearchParams({ q: query })
      if (consoleFilter) params.append('console', consoleFilter)
      const response = await api.get(`/search?${params.toString()}`)
      setResults(response.data.results || [])
    } catch (error) {
      console.error('Search failed:', error)
    } finally {
      setLoading(false)
    }
  }
  
  return (
    <div className="max-w-4xl mx-auto">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">Search Games</h1>
        <p className="text-muted-foreground">Find games across RomM library and external databases</p>
      </div>
      
      <form onSubmit={handleSearch} className="mb-8">
        <div className="flex flex-col sm:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search for games..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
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
            disabled={loading || !query.trim()}
            className="px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
          >
            {loading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Search className="h-5 w-5" />}
            Search
          </button>
        </div>
      </form>
      
      {results.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {results.map((game) => (
            <GameCard key={game.id} game={game} />
          ))}
        </div>
      )}
      
      {results.length === 0 && !loading && query && (
        <div className="text-center py-12 text-muted-foreground">
          <Search className="h-12 w-12 mx-auto mb-4 opacity-50" />
          <p>No games found for "{query}"</p>
        </div>
      )}
    </div>
  )
}

function GameCard({ game }: { game: Game }) {
  return (
    <Link to={`/game/${game.id}`} className="group block">
      <div className="rounded-xl border bg-card overflow-hidden hover:shadow-lg transition-shadow">
        <div className="aspect-[4/3] bg-muted relative overflow-hidden">
          {game.cover_url ? (
            <img
              src={game.cover_url}
              alt={game.name}
              className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-muted-foreground">
              <Gamepad2 className="h-12 w-12" />
            </div>
          )}
        </div>
        <div className="p-4">
          <h3 className="font-semibold truncate group-hover:text-primary transition-colors">{game.name}</h3>
          <p className="text-sm text-muted-foreground">{game.console}</p>
        </div>
      </div>
    </Link>
  )
}