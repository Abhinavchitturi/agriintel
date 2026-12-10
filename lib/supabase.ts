import { createClient } from "@supabase/supabase-js"

const directUrl = process.env.NEXT_PUBLIC_SUPABASE_URL!
const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!

// *.supabase.co is blocked by Indian ISPs (MeitY order under the IT Act), so a
// browser in India cannot reach the project directly. In the browser we talk to
// our own origin instead; next.config.js rewrites /supabase/* to the real
// project server-side, where the block does not apply.
const PROXY_PATH = "/supabase"

function resolveUrl(): string {
  if (typeof window === "undefined") return directUrl
  if (process.env.NEXT_PUBLIC_SUPABASE_DIRECT === "true") return directUrl
  return `${window.location.origin}${PROXY_PATH}`
}

export const supabase = createClient(resolveUrl(), key, {
  auth: {
    // Pin the storage key: it is otherwise derived from the URL's hostname,
    // which differs between the proxied and direct URLs and would log users out.
    storageKey: "agriintel-auth",
    persistSession: true,
    autoRefreshToken: true,
    detectSessionInUrl: true,
  },
})

export type Plan = "free" | "pro"

export interface Profile {
  id: string
  email: string
  name: string
  plan: Plan
}
