import { ExternalLink, ChevronRight } from 'lucide-react'
import { cn } from '../lib/utils'

interface MetadataProviderLinksProps {
  providers: Record<string, string>
  variant?: 'inline' | 'cards' | 'list'
  maxVisible?: number
}

const PROVIDER_INFO: Record<string, { name: string; url: string; color: string; icon?: string }> = {
  igdb: { name: 'IGDB', url: 'https://www.igdb.com/games/', color: 'bg-purple-100 text-purple-700' },
  thegamesdb: { name: 'TheGamesDB', url: 'https://thegamesdb.net/game.php?id=', color: 'bg-blue-100 text-blue-700' },
  screen_scraper: { name: 'ScreenScraper', url: 'https://www.screenscraper.fr/gameinfos.php?gameid=', color: 'bg-green-100 text-green-700' },
  mobygames: { name: 'MobyGames', url: 'https://www.mobygames.com/game/', color: 'bg-orange-100 text-orange-700' },
  giantbomb: { name: 'Giant Bomb', url: 'https://www.giantbomb.com/game/', color: 'bg-red-100 text-red-700' },
  steam: { name: 'Steam', url: 'https://store.steampowered.com/app/', color: 'bg-indigo-100 text-indigo-700' },
  gog: { name: 'GOG', url: 'https://www.gog.com/game/', color: 'bg-pink-100 text-pink-700' },
  epic: { name: 'Epic Games', url: 'https://www.epicgames.com/store/en-US/p/', color: 'bg-gray-100 text-gray-700' },
  nintendo: { name: 'Nintendo', url: 'https://www.nintendo.com/store/products/', color: 'bg-red-100 text-red-700' },
  playstation: { name: 'PlayStation Store', url: 'https://store.playstation.com/en-us/product/', color: 'bg-blue-100 text-blue-700' },
  xbox: { name: 'Xbox Store', url: 'https://www.microsoft.com/store/productId/', color: 'bg-green-100 text-green-700' },
}

export function MetadataProviderLinks({
  providers,
  variant = 'cards',
  maxVisible = 6,
}: MetadataProviderLinksProps) {
  const entries = Object.entries(providers)
  const visibleEntries = entries.slice(0, maxVisible)
  const remainingCount = entries.length - maxVisible

  if (entries.length === 0) {
    return (
      <div className="text-sm text-muted-foreground">
        No metadata providers linked
      </div>
    )
  }

  if (variant === 'inline') {
    return (
      <div className="flex flex-wrap items-center gap-2">
        {visibleEntries.map(([provider, externalId]) => (
          <ProviderLinkInline key={provider} provider={provider} externalId={externalId} />
        ))}
        {remainingCount > 0 && (
          <span className="text-xs text-muted-foreground">
            +{remainingCount} more
          </span>
        )}
      </div>
    )
  }

  if (variant === 'list') {
    return (
      <ul className="space-y-2">
        {visibleEntries.map(([provider, externalId]) => (
          <ProviderLinkList key={provider} provider={provider} externalId={externalId} />
        ))}
        {remainingCount > 0 && (
          <li className="text-sm text-muted-foreground">
            +{remainingCount} more providers
          </li>
        )}
      </ul>
    )
  }

  // Default: cards variant
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
      {visibleEntries.map(([provider, externalId]) => (
        <ProviderLinkCard key={provider} provider={provider} externalId={externalId} />
      ))}
      {remainingCount > 0 && (
        <div className={cn(
          'col-span-2 sm:col-span-3 rounded-lg border bg-muted/50 p-3 text-center text-sm text-muted-foreground',
          'flex items-center justify-center'
        )}>
          <ChevronRight className="h-4 w-4 mr-1" />
          +{remainingCount} more providers
        </div>
      )}
    </div>
  )
}

function ProviderLinkInline({ provider, externalId }: { provider: string; externalId: string }) {
  const info = PROVIDER_INFO[provider] || { name: provider, url: '', color: 'bg-gray-100 text-gray-700' }
  const url = info.url + externalId

  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={cn(
        'inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium transition-colors',
        info.color,
        'hover:opacity-80'
      )}
    >
      <ExternalLink className="h-3 w-3" />
      {info.name}
    </a>
  )
}

function ProviderLinkList({ provider, externalId }: { provider: string; externalId: string }) {
  const info = PROVIDER_INFO[provider] || { name: provider, url: '', color: '' }
  const url = info.url + externalId

  return (
    <li>
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="flex items-center gap-3 rounded-lg p-3 text-sm transition-colors hover:bg-muted/50"
      >
        <ExternalLink className="h-5 w-5 text-muted-foreground" />
        <span className="font-medium">{info.name}</span>
        <span className="text-muted-foreground font-mono text-xs">{externalId}</span>
      </a>
    </li>
  )
}

function ProviderLinkCard({ provider, externalId }: { provider: string; externalId: string }) {
  const info = PROVIDER_INFO[provider] || { name: provider, url: '', color: 'bg-gray-100 text-gray-700' }
  const url = info.url + externalId

  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={cn(
        'flex flex-col items-center gap-2 rounded-lg border p-3 text-center transition-all hover:shadow-md hover:border-primary/50',
        info.color.replace('bg-', 'bg-').replace('text-', 'border-')
      )}
    >
      <ExternalLink className={cn('h-6 w-6', info.color.replace('bg-', 'text-'))} />
      <span className="font-medium text-sm">{info.name}</span>
      <span className="font-mono text-xs text-muted-foreground">{externalId.slice(0, 20)}</span>
    </a>
  )
}