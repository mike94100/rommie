import { ListTodo, Plus, Filter, Loader2 } from 'lucide-react'
import { cn } from '../lib/utils'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

export function RequestsPage() {
  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold mb-2">Download Requests</h1>
          <p className="text-muted-foreground">Manage your download requests</p>
        </div>
        <button className="px-4 py-2 rounded-lg bg-primary text-primary-foreground font-medium flex items-center gap-2">
          <Plus className="h-5 w-5" />
          New Request
        </button>
      </div>
      
      <div className="rounded-xl border bg-card">
        <div className="border-b p-4 flex flex-col sm:flex-row gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
            <input
              type="text"
              placeholder="Search requests..."
              className="w-full pl-10 pr-4 py-3 rounded-lg border bg-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <select className="w-full sm:w-48 pl-3 pr-10 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary appearance-none">
            <option value="">All Status</option>
            <option value="PENDING">Pending</option>
            <option value="APPROVED">Approved</option>
            <option value="DOWNLOADING">Downloading</option>
            <option value="COMPLETED">Completed</option>
            <option value="FAILED">Failed</option>
          </select>
        </div>
        
        <div className="divide-y">
          <RequestRow />
          <RequestRow />
          <RequestRow />
        </div>
        
        <div className="p-4 flex items-center justify-center text-muted-foreground">
          No requests yet. Create your first request!
        </div>
      </div>
    </div>
  )
}

function RequestRow() {
  return (
    <div className="p-4 hover:bg-accent/50 transition-colors">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold truncate">Super Mario Bros.</h3>
          <p className="text-sm text-muted-foreground">NES • Requested 2 hours ago</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="px-2 py-1 rounded-full text-xs font-medium bg-yellow-100 text-yellow-800">
            Pending
          </span>
          <button className="text-sm text-muted-foreground hover:text-foreground">View</button>
        </div>
      </div>
    </div>
  )
}