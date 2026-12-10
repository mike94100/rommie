import { Search, Gamepad2, Download, Shield, ArrowRight, Server } from 'lucide-react'
import { Link } from 'react-router-dom'

export function LandingPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-background to-muted/50">
      {/* Hero Section */}
      <section className="relative overflow-hidden py-20 lg:py-32">
        <div className="container mx-auto px-6">
          <div className="max-w-3xl mx-auto text-center">
            <div className="inline-flex items-center gap-2 rounded-full bg-primary/10 px-4 py-1.5 text-sm font-medium text-primary mb-6">
              <Gamepad2 className="h-4 w-4" />
              <span>Self-hosted ROM Management</span>
            </div>
            
            <h1 className="text-4xl lg:text-6xl font-bold tracking-tight mb-6">
              Organize, Search & Download
              <br />
              <span className="text-primary">Game ROMs</span>
              <span className="text-muted-foreground"> effortlessly</span>
            </h1>
            
            <p className="text-lg text-muted-foreground mb-8 max-w-2xl mx-auto">
              Rommie integrates with your RomM library, searches multiple databases,
              and manages downloads from various sources with a modern web interface.
            </p>
            
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <Link
                to="/search"
                className="inline-flex items-center gap-2 rounded-lg bg-primary px-6 py-3 text-base font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
              >
                <Search className="h-5 w-5" />
                Start Searching
              </Link>
              <Link
                to="/library"
                className="inline-flex items-center gap-2 rounded-lg border border-input bg-background px-6 py-3 text-base font-medium hover:bg-accent transition-colors"
              >
                <Gamepad2 className="h-5 w-5" />
                Browse Library
              </Link>
            </div>
          </div>
        </div>
      </section>
      
      {/* Features Section */}
      <section className="py-20 bg-muted/30">
        <div className="container mx-auto px-6">
          <div className="text-center mb-16">
            <h2 className="text-3xl lg:text-4xl font-bold mb-4">Powerful Features</h2>
            <p className="text-muted-foreground text-lg">Everything you need to manage your ROM collection</p>
          </div>
          
          <div className="grid md:grid-cols-3 gap-8">
            <FeatureCard
              icon={Search}
              title="Multi-Source Search"
              description="Search by name via Playmatch or by hash via Hasheous. Results merged with metadata from IGDB, TheGamesDB, and more."
            />
            <FeatureCard
              icon={Gamepad2}
              title="RomM Integration"
              description="Sync your RomM library automatically. All hashes (CRC32, MD5, SHA-1, SHA-256) stored with DAT naming enforcement."
            />
            <FeatureCard
              icon={Download}
              title="Flexible Downloads"
              description="HTTP downloads with atomic moves, torrent downloads via qBittorrent with hardlinks. Priority-based source fallback."
            />
            <FeatureCard
              icon={Shield}
              title="Role-Based Access"
              description="Single-user mode for personal use, or multi-user with OIDC (PocketID, Authentik, Authelia). Admin approval workflow."
            />
            <FeatureCard
              icon={Server}
              title="Toggleable Sources"
              description="LOLROMs (HTTP) and Minerva (torrents) - enable/disable per source. Health monitoring and connectivity tests."
            />
            <FeatureCard
              icon={ArrowRight}
              title="Notifications"
              description="Apprise integration with 70+ services: Discord, Email, Gotify, Ntfy, Telegram, Webhooks, and more."
            />
          </div>
        </div>
      </section>
      
      {/* Auth Modes */}
      <section className="py-20">
        <div className="container mx-auto px-6">
          <div className="text-center mb-16">
            <h2 className="text-3xl lg:text-4xl font-bold mb-4">Two Authentication Modes</h2>
            <p className="text-muted-foreground text-lg">Choose the setup that fits your needs</p>
          </div>
          
          <div className="grid md:grid-cols-2 gap-8 max-w-4xl mx-auto">
            <AuthModeCard
              title="Single User (Admin Only)"
              description="Perfect for personal use. No login page, API key for programmatic access, full admin privileges."
              features={[
                'No username/password required',
                'API key authentication',
                'Full admin access',
                'Simpler deployment',
              ]}
            />
            <AuthModeCard
              title="Multi-User (OIDC)"
              description="For shared instances. Supports PocketID, Authentik, Authelia, and any OIDC provider."
              features={[
                'OIDC / OpenID Connect',
                'Role-based access (Admin/User)',
                'Admin approval workflow',
                'Session management',
              ]}
            />
          </div>
        </div>
      </section>
      
      {/* Footer CTA */}
      <section className="py-20 bg-primary text-primary-foreground">
        <div className="container mx-auto px-6 text-center">
          <h2 className="text-3xl lg:text-4xl font-bold mb-4">Ready to organize your ROMs?</h2>
          <p className="text-primary/80 mb-8 max-w-2xl mx-auto">
            Deploy with Docker Compose in minutes. Connect to RomM, configure sources, and start managing your collection.
          </p>
          <Link
            to="/search"
            className="inline-flex items-center gap-2 rounded-lg bg-primary-foreground px-8 py-4 text-lg font-medium text-primary hover:bg-primary-foreground/90 transition-colors"
          >
            Get Started
            <ArrowRight className="h-5 w-5" />
          </Link>
        </div>
      </section>
    </div>
  )
}

function FeatureCard({ icon: Icon, title, description }: { icon: React.ComponentType<{ className?: string }>; title: string; description: string }) {
  return (
    <div className="rounded-xl border bg-card p-6 shadow-sm hover:shadow-md transition-shadow">
      <div className="mb-4 inline-flex h-12 w-12 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Icon className="h-6 w-6" />
      </div>
      <h3 className="text-xl font-semibold mb-2">{title}</h3>
      <p className="text-muted-foreground">{description}</p>
    </div>
  )
}

function AuthModeCard({ title, description, features }: { title: string; description: string; features: string[] }) {
  return (
    <div className="rounded-xl border bg-card p-6">
      <h3 className="text-xl font-semibold mb-2">{title}</h3>
      <p className="text-muted-foreground mb-6">{description}</p>
      <ul className="space-y-3">
        {features.map((feature, i) => (
          <li key={i} className="flex items-center gap-2 text-sm">
            <span className="h-5 w-5 rounded-full border border-green-500 text-green-500 flex items-center justify-center text-xs">
              ✓
            </span>
            {feature}
          </li>
        ))}
      </ul>
    </div>
  )
}