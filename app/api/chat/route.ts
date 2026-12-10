import { NextRequest, NextResponse } from "next/server"

const BACKEND_URL = (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/+$/, "")

// Backend cold starts plus a reasoning model can take a while; give the
// function room, but stop before the platform kills it so the user gets a
// clear error instead of a hung request.
export const maxDuration = 60
const BACKEND_TIMEOUT_MS = 55_000

export async function POST(request: NextRequest) {
  let body: unknown
  try {
    body = await request.json()
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 })
  }

  try {
    const response = await fetch(`${BACKEND_URL}/api/chat/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        // Pass the real client IP so the backend rate-limits per user, not per Vercel function.
        "X-Forwarded-For": request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "unknown",
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
      cache: "no-store",
    })

    if (!response.ok) {
      const details = await response.text()
      console.error(`Backend ${response.status}: ${details.slice(0, 500)}`)
      return NextResponse.json(
        { error: "Backend error", details },
        { status: response.status === 404 ? 502 : response.status }
      )
    }

    return NextResponse.json(await response.json())
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "TimeoutError"
    console.error("Chat API error:", error)
    return NextResponse.json(
      { error: timedOut ? "Backend timed out" : "Failed to connect to backend" },
      { status: timedOut ? 504 : 502 }
    )
  }
}
