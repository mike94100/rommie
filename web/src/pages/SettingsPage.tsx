import { User, Shield, Database, Clock, Save, Loader2 } from 'lucide-react'
import { cn } from '../lib/utils'

export function SettingsPage() {
  return (
    <div className="max-w-3xl mx-auto">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">Settings</h1>
        <p className="text-muted-foreground">Configure application settings</p>
      </div>
      
      <div className="space-y-8">
        <SettingsSection title="Authentication" icon={Shield}>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Auth Mode</label>
              <select className="w-full md:w-64 px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary">
                <option value="multi">Multi-User (OIDC)</option>
                <option value="single">Single User (Admin Only)</option>
              </select>
            </div>
            
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1">OIDC Issuer</label>
                <input type="url" placeholder="https://auth.example.com" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Client ID</label>
                <input type="text" placeholder="rommie" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Client Secret</label>
              <input type="password" placeholder="••••••••" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              <p className="text-xs text-muted-foreground mt-1">Leave blank to keep current secret</p>
            </div>
            
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1">Admin Groups</label>
                <input type="text" placeholder="rommie-admins,administrators" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
                <p className="text-xs text-muted-foreground mt-1">Comma-separated group names</p>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">User Groups</label>
                <input type="text" placeholder="rommie-users,users" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
                <p className="text-xs text-muted-foreground mt-1">Comma-separated group names</p>
              </div>
            </div>
            
            <div className="flex items-center gap-3">
              <input type="checkbox" id="oidc-provider-pocketid" className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary" />
              <label htmlFor="oidc-provider-pocketid" className="text-sm">
                PocketID Provider (auto-configure endpoints)
              </label>
            </div>
          </div>
        </SettingsSection>
        
        <SettingsSection title="RomM Integration" icon={Database}>
          <div className="space-y-4">
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1">RomM URL</label>
                <input type="url" placeholder="http://romm:8080" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">API Key</label>
                <input type="password" placeholder="••••••••" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Library Path</label>
              <input type="text" placeholder="/roms" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
            
            <div className="grid md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1">Sync on Startup</label>
                <div className="flex items-center gap-3">
                  <input type="checkbox" id="sync-startup" className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary" checked />
                  <label htmlFor="sync-startup" className="text-sm">Enabled</label>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Sync CRON</label>
                <input type="text" placeholder="0 3 * * *" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
                <p className="text-xs text-muted-foreground mt-1">Default: Daily at 3 AM</p>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Incremental Sync Interval</label>
                <input type="text" placeholder="0 */6 * * *" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
                <p className="text-xs text-muted-foreground mt-1">Default: Every 6 hours</p>
              </div>
            </div>
          </div>
        </SettingsSection>
        
        <SettingsSection title="Downloads" icon={Download}>
          <div className="space-y-4">
            <div className="grid md:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium mb-1">Max Concurrent</label>
                <input type="number" min="1" max="10" value={1} className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Timeout (seconds)</label>
                <input type="number" min="60" value={3600} className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Retry Attempts</label>
                <input type="number" min="0" max="10" value={3} className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
              </div>
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Staging Path</label>
              <input type="text" placeholder="/downloads/staging" className="w-full px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary" />
            </div>
          </div>
        </SettingsSection>
        
        <SettingsSection title="DAT Naming" icon={Shield}>
          <div className="space-y-4">
            <div className="flex items-center gap-3">
              <input type="checkbox" id="dat-naming-enabled" className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary" checked />
              <label htmlFor="dat-naming-enabled" className="text-sm font-medium">Enforce DAT naming conventions</label>
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Default Source</label>
              <select className="w-full md:w-64 px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary">
                <option value="no-intro">No-Intro</option>
                <option value="redump">Redump</option>
                <option value="tosec">TOSEC</option>
              </select>
            </div>
            
            <div>
              <label className="block text-sm font-medium mb-1">Console Overrides (JSON)</label>
              <textarea
                rows={4}
                placeholder='{"nes": "no-intro", "ps1": "redump"}'
                className="w-full font-mono px-4 py-3 rounded-lg border bg-background focus:outline-none focus:ring-2 focus:ring-primary"
              ></textarea>
            </div>
          </div>
        </SettingsSection>
        
        <div className="flex justify-end gap-3 pt-4 border-t">
          <button className="px-6 py-3 rounded-lg border border-input bg-background font-medium">
            Cancel
          </button>
          <button className="px-6 py-3 rounded-lg bg-primary text-primary-foreground font-medium flex items-center gap-2">
            <Save className="h-5 w-5" />
            Save Settings
          </button>
        </div>
      </div>
    </div>
  )
}

function SettingsSection({ title, icon: Icon, children }: { title: string; icon: React.ComponentType<{ className?: string }>; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border bg-card p-6">
      <div className="flex items-center gap-3 mb-6">
        <div className="p-2 rounded-lg bg-primary/10 text-primary">
          <Icon className="h-5 w-5" />
        </div>
        <h2 className="text-xl font-semibold">{title}</h2>
      </div>
      {children}
    </div>
  )
}