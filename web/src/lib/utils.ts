import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatBytes(bytes: number, decimals = 2) {
  if (bytes === 0) return '0 Bytes'
  const k = 1024
  const dm = decimals < 0 ? 0 : decimals
  const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB', 'PB', 'EB', 'ZB', 'YB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i]
}

export function formatDate(date: string | Date) {
  return new Date(date).toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

export function formatDateTime(date: string | Date) {
  return new Date(date).toLocaleString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function getInitials(name: string) {
  return name
    .split(' ')
    .map((n) => n[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)
}

export function truncate(str: string, length: number) {
  if (str.length <= length) return str
  return str.slice(0, length) + '...'
}

/**
 * Extract a human-readable message from an axios/FastAPI error.
 *
 * FastAPI returns `{ detail: string }` for HTTP errors and
 * `{ detail: [{ msg, ... }] }` for 422 validation failures; both are
 * surfaced verbatim so server text (e.g. seed-confirm 409/502 details)
 * reaches the user. Anything unrecognised falls back to `fallback`.
 */
export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (error && typeof error === 'object') {
    const response = (error as { response?: unknown }).response
    if (response && typeof response === 'object') {
      const data = (response as { data?: unknown }).data
      if (typeof data === 'string' && data.trim()) {
        return data
      }
      if (data && typeof data === 'object') {
        const detail = (data as { detail?: unknown }).detail
        if (typeof detail === 'string' && detail.trim()) {
          return detail
        }
        if (Array.isArray(detail)) {
          const messages = detail
            .map((item) =>
              item && typeof item === 'object' && 'msg' in item
                ? String((item as { msg?: unknown }).msg ?? '')
                : '',
            )
            .filter((msg) => msg.trim() !== '')
          if (messages.length > 0) {
            return messages.join('; ')
          }
        }
      }
    }
  }
  return fallback
}