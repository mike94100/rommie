import { Outlet, NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { cn } from '../lib/utils'
import {
  LayoutDashboard,
  Search,
  Gamepad2,
  ListTodo,
  Download,
  Server,
  Settings,
  LogOut,
  User,
  ChevronRight,
} from 'lucide-react'

export function Layout() {
  const { user, logout } = useAuth()
  const location = useLocation()
  
  const navItems = [
    { href: '/search', label: 'Search', icon: Search },
    { href: '/library', label: 'Library', icon: Gamepad2 },
    { href: '/requests', label: 'Requests', icon: ListTodo },
  ]
  
  const adminNavItems = [
    { href: '/downloads', label: 'Downloads', icon: Download },
    { href: '/sources', label: 'Sources', icon: Server },
    { href: '/settings', label: 'Settings', icon: Settings },
  ]

  return (
    <div className="min-h-screen bg-background">
      <aside className="fixed left-0 top-0 z-40 w-64 h-screen border-r bg-card transition-all">
        <div className="flex h-16 items-center gap-2 border-b px-6">
          <Gamepad2 className="h-8 w-8 text-primary" />
          <span className="font-bold text-xl">Rommie</span>
        </div>
        
        <nav className="flex flex-col gap-1 p-4">
          {navItems.map((item) => (
            <NavLink
              key={item.href}
              to={item.href}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-primary text-primary-foreground'
                    : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                )
              }
            >
              <item.icon className="h-5 w-5" />
              {item.label}
            </NavLink>
          ))}
          
          {user?.role === 'admin' && (
            <>
              <hr className="my-4 border-border" />
              {adminNavItems.map((item) => (
                <NavLink
                  key={item.href}
                  to={item.href}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                      isActive
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground'
                    )
                  }
                >
                  <item.icon className="h-5 w-5" />
                  {item.label}
                </NavLink>
              ))}
            </>
          )}
        </nav>
        
        <div className="absolute bottom-0 left-0 right-0 border-t p-4">
          <div className="flex items-center gap-3">
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{user?.name || user?.email}</p>
              <p className="text-xs text-muted-foreground capitalize">{user?.role}</p>
            </div>
            <button
              onClick={() => logout()}
              className="text-muted-foreground hover:text-foreground transition-colors"
              title="Logout"
            >
              <LogOut className="h-5 w-5" />
            </button>
          </div>
        </div>
      </aside>
      
      <main className="lg:pl-64">
        <header className="sticky top-0 z-30 w-full border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
          <div className="flex h-16 items-center gap-4 px-6">
            <h1 className="text-lg font-semibold">
              {location.pathname === '/' ? 'Rommie' : location.pathname.split('/')[1]?.replace('-', ' ')}
            </h1>
          </div>
        </header>
        
        <div className="p-6">
          <Outlet />
        </div>
      </main>
    </div>
  )
}