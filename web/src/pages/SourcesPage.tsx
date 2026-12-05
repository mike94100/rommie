import { Plus, ToggleLeft, ToggleRight, Wifi, WifiOff, Loader2, RotateCcw, Settings } from 'lucide-react'
import { cn } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function SourcesPage() {
  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold mb-2">Download Sources</h1>
          <p className="text-muted-foreground">Configure and manage download sources</p>
        </div>
        <button className="px-4 py-2 rounded-lg bg-primary text-primary-foreground font-medium flex items-center gap-2">
          <Plus className="h-5 w-5" />
          Add Source
        </button>
      </div>
      
      <div className="space-y-4">
        <SourceCard />
        <SourceCard />
      </div>
      
      <div className="mt-8 rounded-xl border bg-card p-6">
        <h3 className="text-lg font-semibold mb-4">Add New Source</h3>
        <p className="text-muted-foreground mb-4">Configure a new download source</p>
        <form className="space-y-4 max-w-md">
          <div>
            <label className="block text-sm font-medium mb-1">Source ID</label>
            <input type="text" placeholder="e.g., my-source" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Name</label>
            <input type="text" placeholder="My Custom Source" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Type</label>
            <select className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary">
              <option value="http">HTTP</option>
              <option value="torrent">Torrent</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Priority</label>
            <input type="number" min="1" max="100" value={10} className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
          </div>
          <div className="flex items-center gap-3">
            <button type="submit" className="px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium">
              Add Source
            </button>
            <button type="button" className="px-6 py-3 rounded-lg border border-input bg-background font-medium">
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function SourceCard() {
  const enabled = true
  const healthy = true
  
  return (
    <div className="rounded-xl border bg-card p-6">
      <div className="flex items-start justify-between mb-4">
        <div className="flex-1">
          <div className="flex items-center gap-3 mb-2">
            <h3 className="text-xl font-semibold">LOLROMs</h3>
            <span className={cn(
              'px-2 py-1 rounded-full text-xs font-medium',
              enabled ? 'bg-green-100 text-green-800' : 'bg-gray-100 text-gray-800'
            )}>
              {enabled ? 'Enabled' : 'Disabled'}
            </span>
            <span className={cn(
              'px-2 py-1 rounded-full text-xs font-medium',
              healthy ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'
            )}>
              {healthy ? <Wifi className="h-3 w-3 inline mr-1" /> : <WifiOff className="h-3 w-3 inline mr-1" />}
              {healthy ? 'Healthy' : 'Degraded'}
            </span>
          </div>
          <p className="text-sm text-muted-foreground">HTTP source • Priority: 10 • Rate limit: 0.5 req/s</p>
        </div>
        <div className="flex items-center gap-2">
          <button className={cn(
            'relative inline-flex h-10 w-20 items-center rounded-full transition-colors',
            enabled ? 'bg-primary' : 'bg-muted'
          )}>
            <span className={cn(
              'inline-block h-6 w-6 transform rounded-full bg-white shadow-lg transition-transform',
              enabled ? 'translate-x-10' : 'translate-x-0'
            )} />
          </button>
          <button className="ml-4 p-2 rounded-lg hover:bg-accent transition-colors" title="Configure">
            <Settings className="h-5 w-5" />
          </button>
          <button className="p-2 rounded-lg hover:bg-accent transition-colors" title="Test">
            <RotateCcw className="h-5 w-5" />
          </button>
        </div>
      </div>
      
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mt-4 p-4 rounded-lg bg-muted">
        <div>
          <p className="text-xs text-muted-foreground">Base URL</p>
          <p className="font-mono text-sm">https://lolroms.com</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Rate Limit</p>
          <p className="font-mono text-sm">0.5 req/s</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Last Checked</p>
          <p className="font-mono text-sm">2 hours ago</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Status</p>
          <p className="font-mono text-sm text-green-600">Healthy</p>
        </div>
      </div>
    </div>
  )
}