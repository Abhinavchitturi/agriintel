"use client"

import Link from "next/link"
import { useEffect, useState } from "react"
import { motion } from "framer-motion"
import { Leaf, CheckCircle, AlertCircle } from "lucide-react"
import type { EmailOtpType } from "@supabase/supabase-js"
import { supabase } from "@/lib/supabase"

// The default Supabase confirmation link points at <ref>.supabase.co, which is
// blocked in India. The "Confirm signup" email template should instead link to
//   {{ .SiteURL }}/auth/confirmed?token_hash={{ .TokenHash }}&type=email
// and this page verifies the token through our proxied client.
export default function EmailConfirmedPage() {
  const [status, setStatus] = useState<"verifying" | "ok" | "error">("verifying")
  const [errorMsg, setErrorMsg] = useState("")

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const tokenHash = params.get("token_hash")
    const type = (params.get("type") ?? "email") as EmailOtpType
    const urlError = params.get("error_description") ??
      new URLSearchParams(window.location.hash.slice(1)).get("error_description")

    if (urlError) {
      setErrorMsg(urlError)
      setStatus("error")
      return
    }
    if (!tokenHash) {
      // Old-style link: Supabase already verified before redirecting here.
      setStatus("ok")
      return
    }
    supabase.auth.verifyOtp({ token_hash: tokenHash, type }).then(({ error }) => {
      if (error) {
        setErrorMsg(error.message)
        setStatus("error")
      } else {
        setStatus("ok")
      }
    })
  }, [])

  if (status === "verifying") {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <motion.div
          animate={{ rotate: 360 }}
          transition={{ duration: 1, repeat: Infinity, ease: "linear" }}
          className="w-8 h-8 border-2 border-agri-200 border-t-agri-600 rounded-full"
        />
      </div>
    )
  }

  const ok = status === "ok"
  return (
    <div className="min-h-screen bg-background flex items-center justify-center px-4">
      <motion.div
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="w-full max-w-md text-center"
      >
        <Link href="/" className="inline-flex items-center gap-2 mb-8">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-agri-500 to-agri-700 flex items-center justify-center shadow-lg">
            <Leaf className="w-6 h-6 text-white" />
          </div>
          <span className="font-display font-bold text-2xl text-gray-900 dark:text-white">AgriIntel</span>
        </Link>

        <div className="bg-white dark:bg-gray-900 rounded-2xl border border-gray-200 dark:border-gray-800 p-10 shadow-xl">
          <div className="w-16 h-16 rounded-full bg-agri-100 dark:bg-agri-900/40 flex items-center justify-center mx-auto mb-5">
            {ok
              ? <CheckCircle className="w-8 h-8 text-agri-600 dark:text-agri-400" />
              : <AlertCircle className="w-8 h-8 text-red-500" />}
          </div>

          <h1 className="text-2xl font-bold text-gray-900 dark:text-white mb-2">
            {ok ? "Email confirmed!" : "Confirmation failed"}
          </h1>
          <p className="text-gray-500 dark:text-gray-400 mb-8">
            {ok
              ? "Your account is ready. Sign in to start getting AI-powered farming guidance."
              : `${errorMsg || "This link is invalid or has expired."} Try signing up again to get a new link.`}
          </p>

          <Link
            href={ok ? "/chat" : "/signup"}
            className="inline-flex items-center justify-center w-full py-3 px-6 rounded-xl bg-gradient-to-r from-agri-600 to-agri-700 text-white font-semibold hover:from-agri-700 hover:to-agri-800 transition-all shadow-md"
          >
            {ok ? "Start using AgriIntel" : "Back to sign up"}
          </Link>
        </div>
      </motion.div>
    </div>
  )
}
