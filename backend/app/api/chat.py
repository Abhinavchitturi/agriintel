from fastapi import APIRouter, HTTPException, Request
from app.config import settings
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime
import logging
import asyncio
import hashlib
import time
import httpx
import groq

logger = logging.getLogger(__name__)
router = APIRouter()


# Shared client: reusing the connection pool saves a TLS handshake per request.
_http: Optional[httpx.AsyncClient] = None


def _client() -> httpx.AsyncClient:
    global _http
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient(timeout=5.0)
    return _http


# token-hash -> (is_pro, expires_at). Plan changes are rare; a short TTL avoids
# two Supabase round-trips on every message without trusting the client.
_PRO_CACHE_TTL = 60.0
_pro_cache: Dict[str, Tuple[bool, float]] = {}


async def _verify_pro_via_supabase(token: str) -> bool:
    """Verify plan=pro by checking the profiles table using the user's JWT."""
    if not token or not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        return False

    cache_key = hashlib.sha256(token.encode()).hexdigest()
    now = time.monotonic()
    cached = _pro_cache.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]

    base = settings.SUPABASE_URL.rstrip("/")
    key = settings.SUPABASE_SERVICE_ROLE_KEY
    try:
        client = _client()
        user_resp = await client.get(
            f"{base}/auth/v1/user",
            headers={"Authorization": f"Bearer {token}", "apikey": key},
        )
        if user_resp.status_code != 200:
            return False
        user_id = user_resp.json().get("id")
        if not user_id:
            return False

        profile_resp = await client.get(
            f"{base}/rest/v1/profiles",
            params={"id": f"eq.{user_id}", "select": "plan"},
            headers={"Authorization": f"Bearer {key}", "apikey": key},
        )
        if profile_resp.status_code != 200:
            return False
        rows = profile_resp.json()
        is_pro = bool(rows) and rows[0].get("plan") == "pro"
    except Exception as e:
        logger.warning(f"Supabase plan check failed: {e}")
        return False

    if len(_pro_cache) > 5000:
        _pro_cache.clear()
    _pro_cache[cache_key] = (is_pro, now + _PRO_CACHE_TTL)
    return is_pro


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="User's agricultural question")
    language: str = Field(default="en", description="Language code (en, hi, te, ta, kn, mr, pa, or)")
    location: Optional[str] = Field(default=None, description="Location for localized advice")
    conversation_history: Optional[List[Dict[str, str]]] = Field(
        default=None, description="Previous messages [{role, content}]"
    )
    plan: str = Field(default="free", description="User plan: 'free' or 'pro'")
    model_id: Optional[str] = Field(default=None, description="Pro model tier: fasal, vriddhi, samriddhi")
    user_token: Optional[str] = Field(default=None, description="Supabase JWT for server-side plan verification")


class ChatResponse(BaseModel):
    answer: str
    confidence: float
    generation_time: float
    model: str
    processing_mode: str
    weather_data: Optional[Dict[str, Any]] = None
    sources: Optional[List[Dict[str, Any]]] = None
    metadata: Optional[Dict[str, Any]] = None


class SimpleChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    language: str = Field(default="en")
    location: Optional[str] = None


@router.post("/", response_model=ChatResponse)
async def chat_query(request: ChatRequest, http_request: Request):
    try:
        app = http_request.app
        groq_service = app.state.groq_service
        weather_service = app.state.weather_service
        rag_service = app.state.rag_service

        start_time = datetime.now()

        _greeting_words = {"hi", "hello", "hey", "thanks", "thank you", "ok", "okay", "bye", "good morning", "good evening", "namaste"}
        _query_lower = request.query.strip().lower().rstrip("!.")
        claimed_pro = request.plan == "pro"
        wants_rag = claimed_pro and _query_lower not in _greeting_words and len(request.query.split()) > 2

        async def resolve_pro() -> bool:
            # Server-side plan enforcement: verify via Supabase JWT; trust the
            # client only when Supabase is not configured (local dev).
            if not claimed_pro:
                return False
            if settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
                return await _verify_pro_via_supabase(request.user_token or "")
            logger.warning("Supabase not configured — skipping server-side Pro verification")
            return True

        async def fetch_weather():
            if not request.location:
                return None
            try:
                return await weather_service.get_agricultural_weather(request.location)
            except Exception as e:
                logger.warning(f"Weather fetch failed: {e}")
                return None

        async def fetch_rag():
            if not wants_rag:
                return None, [], 0
            try:
                return await rag_service.search_chunks(request.query)
            except Exception as e:
                logger.warning(f"RAG search failed: {e}")
                return None, [], 0

        # These are independent — run them concurrently instead of back to back.
        is_pro, weather_data, (context, sources, chunks_used) = await asyncio.gather(
            resolve_pro(), fetch_weather(), fetch_rag()
        )
        if not is_pro:
            context, sources, chunks_used = None, [], 0
            if claimed_pro:
                logger.info("Client claimed pro but verification failed — serving free tier")

        effective_plan = "pro" if is_pro else "free"

        groq_response = await groq_service.agricultural_query(
            query=request.query,
            context=context,
            location=request.location,
            weather_data=weather_data,
            language=request.language,
            plan=effective_plan,
            model_id=request.model_id if is_pro else None,
            conversation_history=request.conversation_history,
        )

        total_time = (datetime.now() - start_time).total_seconds()

        # Confidence: RAG-based for pro, query-specificity-based for free
        if is_pro:
            confidence = min(0.95, 0.72 + (chunks_used * 0.04))
        else:
            # Base: higher when location is known + query is specific
            base = 0.60
            if request.location:
                base += 0.10
            query_words = len(request.query.split())
            base += min(0.08, query_words * 0.006)
            # Deterministic ±3% variation per query so same question = same score
            q_hash = int(hashlib.md5(request.query.lower().encode()).hexdigest(), 16)
            variation = ((q_hash % 7) - 3) * 0.005
            confidence = round(min(0.84, max(0.58, base + variation)), 2)

        response = ChatResponse(
            answer=groq_response.content,
            confidence=confidence,
            generation_time=groq_response.latency_ms / 1000,
            model=groq_response.model,
            processing_mode=("pro_rag" if chunks_used > 0 else "pro_direct") if is_pro else "free_basic",
            weather_data=weather_data,
            sources=sources if is_pro else None,
            metadata={
                "chunks_used": chunks_used,
                "location": request.location,
                "language": request.language,
                "timestamp": datetime.now().isoformat(),
            },
        )

        logger.info(f"Query processed in {total_time:.3f}s | plan={effective_plan} | chunks={chunks_used}")
        return response

    except groq.AuthenticationError as e:
        logger.error(f"Groq rejected the API key: {e}")
        raise HTTPException(status_code=503, detail="AI provider rejected the API key (check GROQ_API_KEY)")
    except groq.NotFoundError as e:
        logger.error(f"Groq model not found: {e}")
        raise HTTPException(status_code=503, detail="AI model unavailable (retired by Groq? check GROQ_MODEL_*)")
    except groq.RateLimitError as e:
        logger.warning(f"Groq rate limit: {e}")
        raise HTTPException(status_code=429, detail="AI provider is busy. Please try again in a minute.")
    except (groq.APITimeoutError, groq.APIConnectionError) as e:
        logger.warning(f"Groq unreachable: {e}")
        raise HTTPException(status_code=504, detail="AI provider timed out. Please try again.")
    except Exception as e:
        logger.error(f"Chat query error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Query processing failed")


@router.post("/simple")
async def simple_chat(request: SimpleChatRequest, http_request: Request):
    try:
        groq_service = http_request.app.state.groq_service
        weather_service = http_request.app.state.weather_service

        weather_data = None
        if request.location:
            weather_data = await weather_service.get_current_weather(request.location)

        response = await groq_service.agricultural_query(
            query=request.query,
            location=request.location,
            weather_data=weather_data,
            language=request.language,
        )

        return {
            "answer": response.content,
            "model": response.model,
            "latency_ms": response.latency_ms,
            "weather_data": weather_data,
        }

    except Exception as e:
        logger.error(f"Simple chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/models")
async def list_models(http_request: Request):
    """Persona -> Groq model actually in use (after any startup fallback)."""
    models = getattr(http_request.app.state.groq_service, "models", {})
    return {"models": [{"persona": tier, "id": model_id} for tier, model_id in models.items()]}
