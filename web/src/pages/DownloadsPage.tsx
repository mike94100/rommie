import { Download, Loader2, RotateCcw, Trash2, Eye } from 'lucide-react'
import { cn, formatBytes, formatDateTime } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function DownloadsPage() {
  return (
    <div className="max-w-7xl mx-auto">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">Download Jobs</h1>
        <p className="text-muted-foreground">Monitor and manage active downloads</p>
      </div>
      
      <div className="rounded-xl border bg-card">
        <div className="border-b p-4 flex flex-col sm:flex-row gap-4 justify-between">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              placeholder="Search downloads..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <select className="w-full sm:w-48 pl-3 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none">
            <option value="">All Status</option>
            <option value="QUEUED">Queued</option>
            <option value="DOWNLOADING">Downloading</option>
            <option value="VERIFYING">Verifying</option>
            <option value="COMPLETED">Completed</option>
            <option value="FAILED">Failed</option>
          </select>
        </div>
        
        <div className="divide-y">
          <DownloadRow />
          <DownloadRow />
          <DownloadRow />
        </div>
        
        <div className="p-4 flex items-center justify-center text-muted-foreground">
          No download jobs yet.
        </div>
      </div>
    </div>
  )
}

function DownloadRow() {
  return (
    <div className="p-4 hover:bg-accent/50 transition-colors">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-3">
            <h3 className="font-semibold truncate">The Legend of Zelda</h3>
            <span className={cn(
              'px-2 py-1 rounded-full text-xs font-medium',
              'bg-blue-100 text-blue-800'
            )}>
              Downloading
            </span>
            <span className="text-sm text-muted-foreground">HTTP</span>
          </div>
          <p className="text-sm text-muted-foreground truncate">https://lolroms.com/download/zelda.nes</p>
        </div>
        <div className="flex items-center gap-4 sm:ml-4">
          <div className="w-48">
            <div className="h-2 bg-muted rounded-full overflow-hidden mb-1">
              <div className="h-full bg-primary rounded-full transition-all" style={{ width: '65%' }} />
            </div>
            <p className="text-xs text-muted-foreground">65% • 18.2 MB / 28.0 MB</p>
          </div>
          <div className="flex items-center gap-2">
            <button className="p-2 rounded-lg hover:bg-accent transition-colors" title="Retry">
              <RotateCcw className="h-4 w-4" />
            </button>
            <button className="p-2 rounded-lg hover:bg-accent transition-colors" title="View">
              <Eye className="h-4 w-4" />
            </button>
            <button className="p-2 rounded-lg hover:bg-red-100 text-red-600 transition-colors" title="Cancel">
              <Trash2 className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}