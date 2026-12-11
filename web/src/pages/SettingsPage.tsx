import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Lock, Save } from 'lucide-react'

import { api } from '../lib/api'
import { LoadingSpinner } from '../components/ui/LoadingSpinner'

interface SettingsField {
  value: unknown
  locked: boolean
  secret: boolean
}

interface AdminSettings {
  fields: Record<string, SettingsField>
  config_path: string | null
  writable: boolean
}

const SECTION_TITLES: Record<string, string> = {
  app: 'Application',
  auth: 'Authentication',
  romm: 'RomM Integration',
  search: 'Search',
  sources: 'Download Sources',
  downloads: 'Downloads',
  database: 'Database',
  valkey: 'Valkey',
  celery: 'Celery',
  apprise: 'Notifications',
  dat_naming: 'DAT Naming',
  backup: 'Backups',
}

function stringifyValue(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function coerceValue(raw: string, original: unknown): unknown {
  if (typeof original === 'number') return Number(raw)
  if (typeof original === 'boolean') return raw === 'true'
  if (original !== null && typeof original === 'object') return JSON.parse(raw) as unknown
  return raw
}

export function SettingsPage() {
  const queryClient = useQueryClient()
  const { data, isLoading, error } = useQuery<AdminSettings, Error>({
    queryKey: ['admin-settings'],
    queryFn: async () => {
      const response = await api.get('/admin/settings')
      return response.data as AdminSettings
    },
  })

  const [form, setForm] = useState<Record<string, string>>({})
  const [saveError, setSaveError] = useState<string | null>(null)

  useEffect(() => {
    if (!data) return
    const initial: Record<string, string> = {}
    for (const [path, field] of Object.entries(data.fields)) {
      if (!field.locked && !field.secret) initial[path] = stringifyValue(field.value)
    }
    setForm(initial)
  }, [data])

  const sections = useMemo(() => {
    if (!data) return []
    const grouped = new Map<string, Array<[string, SettingsField]>>()
    for (const [path, field] of Object.entries(data.fields)) {
      const section = path.split('.')[0]
      const list = grouped.get(section) ?? []
      list.push([path, field])
      grouped.set(section, list)
    }
    return [...grouped.entries()]
  }, [data])

  const mutation = useMutation({
    mutationFn: async (updates: Record<string, unknown>) => {
      const response = await api.patch('/admin/settings', { updates })
      return response.data as AdminSettings
    },
    onSuccess: () => {
      setSaveError(null)
      void queryClient.invalidateQueries({ queryKey: ['admin-settings'] })
    },
    onError: (err) => {
      setSaveError(err instanceof Error ? err.message : 'Failed to save settings')
    },
  })

  const handleSave = () => {
    if (!data) return
    const updates: Record<string, unknown> = {}
    for (const [path, field] of Object.entries(data.fields)) {
      if (field.locked || field.secret) continue
      const raw = form[path] ?? stringifyValue(field.value)
      const coerced = coerceValue(raw, field.value)
      if (JSON.stringify(coerced) !== JSON.stringify(field.value)) updates[path] = coerced
    }
    if (Object.keys(updates).length === 0) {
      setSaveError('No changes to save')
      return
    }
    mutation.mutate(updates)
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[50vh]">
        <LoadingSpinner size="lg" />
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="max-w-3xl mx-auto">
        <div className="rounded-xl border bg-red-50 border-red-200 p-6 text-red-700">
          Failed to load settings: {error?.message ?? 'unknown error'}
        </div>
      </div>
    )
  }

  return (
    <div className="max-w-3xl mx-auto">
      <div className="mb-8">
        <h1 className="text-3xl font-bold mb-2">Settings</h1>
        <p className="text-muted-foreground">
          Values backed by the config file can be edited and saved. Values set via
          environment variables are locked, as are all secrets.
        </p>
        {!data.writable && (
          <p className="mt-2 text-sm text-amber-700">
            {data.config_path
              ? `Config file ${data.config_path} is not writable from this container.`
              : 'No config file is loaded (environment-only mode); settings are read-only.'}
          </p>
        )}
      </div>

      <div className="space-y-8">
        {sections.map(([section, entries]) => (
          <SettingsSection key={section} title={SECTION_TITLES[section] ?? section}>
            <div className="space-y-4">
              {entries.map(([path, field]) => (
                <div key={path}>
                  <label className="mb-1 flex items-center gap-2 text-sm font-medium">
                    {path}
                    {field.locked && (
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <Lock className="h-3 w-3" /> locked
                      </span>
                    )}
                  </label>
                  {typeof field.value === 'boolean' && !field.locked ? (
                    <input
                      type="checkbox"
                      checked={(form[path] ?? String(field.value)) === 'true'}
                      onChange={(e) => setForm({ ...form, [path]: String(e.target.checked) })}
                      className="h-4 w-4 rounded border-gray-300"
                    />
                  ) : (
                    <input
                      type={field.secret ? 'password' : typeof field.value === 'number' ? 'number' : 'text'}
                      value={
                        field.locked || field.secret
                          ? field.secret
                            ? '••••••••'
                            : stringifyValue(field.value)
                          : (form[path] ?? '')
                      }
                      disabled={field.locked || field.secret}
                      onChange={(e) => setForm({ ...form, [path]: e.target.value })}
                      className="w-full rounded-lg border bg-background px-4 py-3 focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-60 md:w-96"
                    />
                  )}
                </div>
              ))}
            </div>
          </SettingsSection>
        ))}

        {saveError && (
          <div className="rounded-lg bg-red-50 border border-red-200 p-4 text-sm text-red-700">
            {saveError}
          </div>
        )}

        <div className="flex justify-end gap-3 border-t pt-4">
          <button
            onClick={handleSave}
            disabled={!data.writable || mutation.isPending}
            className="flex items-center gap-2 rounded-lg bg-primary px-6 py-3 font-medium text-primary-foreground disabled:opacity-50"
          >
            <Save className="h-5 w-5" />
            {mutation.isPending ? 'Saving…' : 'Save Settings'}
          </button>
        </div>
      </div>
    </div>
  )
}

function SettingsSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border bg-card p-6">
      <h2 className="mb-6 text-xl font-semibold">{title}</h2>
      {children}
    </div>
  )
}
