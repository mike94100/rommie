import { useParams, Link } from 'react-router-dom'
import { Loader2, X, Check, Download, Clock, AlertCircle, CheckCircle, XCircle, ArrowLeft } from 'lucide-react'
import { cn, formatDate } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function RequestDetailPage() {
  const { id } = useParams()
  
  return (
    <div className="max-w-2xl mx-auto">
      <div className="mb-8">
        <Link to="/requests" className="text-sm text-muted-foreground hover:text-foreground flex items-center gap-1 mb-4">
          <ArrowLeft className="h-4 w-4" />
          Back to Requests
        </Link>
        <h1 className="text-3xl font-bold">Request Details</h1>
        <p className="text-muted-foreground">Request ID: {id}</p>
      </div>
      
      <div className="space-y-6">
        <div className="rounded-xl border bg-card p-6">
          <div className="flex items-start justify-between mb-6">
            <div>
              <h2 className="text-xl font-semibold">Super Mario Bros.</h2>
              <p className="text-muted-foreground">NES • Requested by user@example.com</p>
            </div>
            <span className={cn(
              'px-3 py-1 rounded-full text-sm font-medium',
              'bg-yellow-100 text-yellow-800'
            )}>
              <Clock className="h-4 w-4 inline mr-1" />
              Pending
            </span>
          </div>
          
          <div className="grid grid-cols-2 gap-4 mb-6">
            <div>
              <p className="text-sm text-muted-foreground">Requested</p>
              <p className="font-medium">Dec 5, 2026 10:30 AM</p>
            </div>
            <div>
              <p className="text-sm text-muted-foreground">Priority</p>
              <p className="font-medium">Normal (5)</p>
            </div>
          </div>
          
          <div className="rounded-lg bg-muted p-4 mb-6">
            <p className="text-sm text-muted-foreground mb-2">Hashes</p>
            <div className="font-mono text-sm space-y-1">
              <div><span className="text-muted-foreground">CRC32: </span><code>1a2b3c4d</code></div>
              <div><span className="text-muted-foreground">MD5: </span><code>abcdef1234567890...</code></div>
              <div><span className="text-muted-foreground">SHA-1: </span><code>fedcba0987654321...</code></div>
              <div><span className="text-muted-foreground">SHA-256: </span><code>1234567890abcdef...</code></div>
            </div>
          </div>
          
          <div className="flex flex-wrap gap-3">
            <button className="px-4 py-2 rounded-lg bg-primary text-primary-foreground font-medium flex items-center gap-2">
              <Download className="h-4 w-4" />
              Download (Admin)
            </button>
            <button className="px-4 py-2 rounded-lg bg-green-600 text-white font-medium flex items-center gap-2">
              <Check className="h-4 w-4" />
              Approve
            </button>
            <button className="px-4 py-2 rounded-lg bg-red-600 text-white font-medium flex items-center gap-2">
              <X className="h-4 w-4" />
              Deny
            </button>
          </div>
        </div>
        
        <div className="rounded-xl border bg-card p-6">
          <h3 className="text-lg font-semibold mb-4">Progress</h3>
          <div className="space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-full border-2 border-primary border-t-transparent animate-spin" />
              <div className="flex-1">
                <p className="font-medium">Downloading from LOLROMs</p>
                <p className="text-sm text-muted-foreground">45% • 12.5 MB / 28.3 MB • 2.1 MB/s</p>
              </div>
            </div>
            <div className="h-2 bg-muted rounded-full overflow-hidden">
              <div className="h-full bg-primary rounded-full transition-all" style={{ width: '45%' }} />
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}