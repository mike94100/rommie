import { Gamepad2, Search, Filter, ChevronDown } from 'lucide-react'
import { cn } from '../lib/utils'

export function LibraryPage() {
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
              placeholder="Search library..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div className="relative">
            <Filter className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <select className="w-full sm:w-48 pl-10 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none">
              <option value="">All Consoles</option>
            </select>
          </div>
          <select className="w-full sm:w-40 pl-3 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none">
            <option value="name">Sort by Name</option>
          </select>
        </div>
      </div>
      
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {[...Array(12)].map((_, i) => (
          <LibraryGameCard key={i} />
        ))}
      </div>
    </div>
  )
}

function LibraryGameCard() {
  return (
    <div className="rounded-xl border bg-card overflow-hidden hover:shadow-lg transition-shadow group">
      <div className="aspect-[4/3] bg-muted relative overflow-hidden">
        <div className="w-full h-full flex items-center justify-center text-muted-foreground">
          <Gamepad2 className="h-12 w-12" />
        </div>
      </div>
      <div className="p-4">
        <h3 className="font-semibold truncate group-hover:text-primary transition-colors">Game Title</h3>
        <p className="text-sm text-muted-foreground">Console Name</p>
      </div>
    </div>
  )
}