/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  turbopack: {},
  experimental: {
    optimizePackageImports: ['lucide-react', '@radix-ui/react-icons'],
  },
  images: {
    remotePatterns: [{ hostname: 'localhost' }],
    formats: ['image/avif', 'image/webp'],
  },
  async rewrites() {
    const rules = [
      {
        source: '/api/backend/:path*',
        destination: `${process.env.BACKEND_URL || 'http://localhost:8000'}/:path*`,
      },
    ]
    // Proxy Supabase through our own domain: *.supabase.co is blocked by ISPs in
    // India, so the browser must never call it directly. See lib/supabase.ts.
    const supabaseUrl = (process.env.NEXT_PUBLIC_SUPABASE_URL || '').replace(/\/+$/, '')
    if (supabaseUrl) {
      rules.push({ source: '/supabase/:path*', destination: `${supabaseUrl}/:path*` })
    }
    return rules
  },
  webpack: (config, { isServer }) => {
    if (!isServer) {
      config.resolve.fallback = {
        ...config.resolve.fallback,
        fs: false,
        net: false,
        tls: false,
      }
    }
    return config
  },
}

module.exports = nextConfig