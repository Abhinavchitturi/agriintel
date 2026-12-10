export interface AgriModel {
  id: string
  name: string
  groqId: string
  tagline: string
  requestLimit: number
  resetHours: number
  badge: string
  badgeColor: string
  /** True if the model accepts image input. Currently only Samriddhi (Qwen 3.8). */
  supportsImages?: boolean
}

export const FREE_MODEL: AgriModel = {
  id: "kisan",
  name: "AgriIntel Kisan",
  // was llama-3.1-8b-instant — retired from Groq's free tier 2026-08-16.
  groqId: "openai/gpt-oss-20b",
  tagline: "Essential farming assistant",
  requestLimit: 20,
  resetHours: 6,
  badge: "Free",
  badgeColor: "text-gray-500",
}

// Kisan = farmer | Fasal = harvest | Vriddhi = growth | Samriddhi = prosperity
//
// Tiers are ordered by capability, not parameter count: speed -> accuracy ->
// reasoning -> vision. Groq removes models fairly often, so verify every groqId
// against `GET https://api.groq.com/openai/v1/models` before shipping a change,
// and keep these IDs in sync with backend/app/config.py.
export const PRO_MODELS: AgriModel[] = [
  {
    id: "fasal",
    name: "AgriIntel Fasal",
    // was llama-3.3-70b-versatile — retired 2026-08-16. Same model as Vriddhi
    // with low reasoning effort, so it stays fast.
    groqId: "openai/gpt-oss-120b",
    tagline: "Fast & accurate for everyday queries",
    requestLimit: 200,
    resetHours: 3,
    badge: "Standard",
    badgeColor: "text-agri-500",
  },
  {
    id: "vriddhi",
    name: "AgriIntel Vriddhi",
    // gpt-oss-120b with high reasoning effort (backend: REASONING_EFFORT).
    groqId: "openai/gpt-oss-120b",
    tagline: "Deep reasoning for complex crop & soil analysis",
    requestLimit: 60,
    resetHours: 3,
    badge: "Advanced",
    badgeColor: "text-blue-500",
  },
  {
    id: "samriddhi",
    name: "AgriIntel Samriddhi",
    // was qwen/qwen3.6-27b — retired 2026-09-14; Qwen 3.8 is Groq's named
    // replacement (multimodal, preview). Backend falls back to gpt-oss-120b
    // automatically if Groq withdraws it.
    groqId: "qwen/qwen3.8-27b",
    tagline: "Photograph an affected crop for visual diagnosis",
    requestLimit: 30,
    resetHours: 3,
    badge: "Elite",
    badgeColor: "text-purple-500",
    supportsImages: true,
  },
]

export const ALL_MODELS: AgriModel[] = [FREE_MODEL, ...PRO_MODELS]

export function getModelById(id: string): AgriModel {
  return ALL_MODELS.find((m) => m.id === id) ?? FREE_MODEL
}

export function isProModel(id: string): boolean {
  return PRO_MODELS.some((m) => m.id === id)
}