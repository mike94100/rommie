import { Gamepad2, Download, Hash, ExternalLink, Clock } from 'lucide-react'
import { cn } from '../lib/utils'
import { Link } from 'react-router-dom'

interface GameCardProps {
  game: {
    id: string
    name: string
    console: string
    region?: string | null
    cover_url?: string | null
    metadata_providers?: Record<string, string>
    dat_name?: string | null
    dat_source?: string | null
  }
  variant?: 'compact' | 'detailed'
  showRequestButton?: boolean
  showDownloadButton?: boolean
  onRequest?: (gameId: string) => void
  onDownload?: (gameId: string) => void
}

export function GameCard({
  game,
  variant = 'compact',
  showRequestButton = false,
  showDownloadButton = false,
  onRequest,
  onDownload,
}: GameCardProps) {
  const isCompact = variant === 'compact'

  return (
    <Link
      to={`/game/${game.id}`}
      className={cn(
        'group block rounded-xl border bg-card overflow-hidden transition-shadow hover:shadow-lg',
        isCompact ? '' : 'flex flex-col'
      )}
    >
      <div className={cn('relative aspect-[4/3] bg-muted overflow-hidden', isCompact ? '' : 'w-full')}>
        {game.cover_url ? (
          <img
            src={game.cover_url}
            alt={game.name}
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
            loading="lazy"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-muted-foreground">
            <Gamepad2 className="h-12 w-12" />
          </div>
        )}
        {game.dat_name && (
          <div className="absolute bottom-2 left-2 right-2">
            <span className="inline-flex items-center gap-1 rounded bg-black/70 px-2 py-1 text-xs text-white">
              <Hash className="h-3 w-3" />
              {game.dat_source === 'redump' ? 'Redump' : game.dat_source === 'tosec' ? 'TOSEC' : 'No-Intro'}
            </span>
          </div>
        )}
      </div>

      <div className={cn('p-4', isCompact ? '' : 'flex-1 flex flex-col')}>
        <div className="flex items-start justify-between gap-2 mb-2">
          <h3 className={cn(
            'font-semibold truncate group-hover:text-primary transition-colors',
            isCompact ? 'text-base' : 'text-lg'
          )}>
            {game.name}
          </h3>
          {game.region && (
            <span className="flex-shrink-0 px-2 py-0.5 rounded text-xs text-muted-foreground bg-muted">
              {game.region}
            </span>
          )}
        </div>

        <p className={cn('text-sm text-muted-foreground mb-3', isCompact ? 'line-clamp-1' : 'flex-1')}>
          {game.console}
        </p>

        {game.metadata_providers && Object.keys(game.metadata_providers).length > 0 && (
          <div className="flex flex-wrap gap-1 mb-3">
            {Object.entries(game.metadata_providers).slice(0, 3).map(([provider, externalId]) => (
              <a
                key={provider}
                href={getProviderUrl(provider, externalId)}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
                onClick={(e) => e.stopPropagation()}
              >
                <ExternalLink className="h-3 w-3" />
                {provider.toUpperCase()}
              </a>
            ))}
            {Object.keys(game.metadata_providers).length > 3 && (
              <span className="inline-flex items-center rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                +{Object.keys(game.metadata_providers).length - 3} more
              </span>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 pt-3 border-t">
          {showRequestButton && (
            <button
              onClick={(e) => { e.preventDefault(); e.stopPropagation(); onRequest?.(game.id) }}
              className="flex-1 flex items-center justify-center gap-2 rounded-lg border border-input bg-background px-3 py-2 text-sm font-medium hover:bg-accent transition-colors"
            >
              <Download className="h-4 w-4" />
              Request
            </button>
          )}
          {showDownloadButton && (
            <button
              onClick={(e) => { e.preventDefault(); e.stopPropagation(); onDownload?.(game.id) }}
              className="flex-1 flex items-center justify-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              <Download className="h-4 w-4" />
              Download
            </button>
          )}
          {!showRequestButton && !showDownloadButton && (
            <span className="flex-1 flex items-center justify-center text-xs text-muted-foreground">
              <Clock className="h-3 w-3 mr-1" />
              In Library
            </span>
          )}
        </div>
      </div>
    </Link>
  )
}

function getProviderUrl(provider: string, externalId: string): string {
  const urls: Record<string, string> = {
    igdb: `https://www.igdb.com/games/${externalId}`,
    thegamesdb: `https://thegamesdb.net/game.php?id=${externalId}`,
    screen_scraper: `https://www.screenscraper.fr/gameinfos.php?gameid=${externalId}`,
    mobygames: `https://www.mobygames.com/game/${externalId}`,
    giantbomb: `https://www.giantbomb.com/game/${externalId}`,
    steam: `https://store.steampowered.com/app/${externalId}`,
  }
  return urls[provider] || `https://www.google.com/search?q=${encodeURIComponent(provider + ' ' + externalId)}`
}