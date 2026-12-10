import pytest
from unittest.mock import MagicMock, patch
from app.services.groq_service import GroqService


@pytest.fixture
def groq_no_key():
    with patch("app.services.groq_service.settings") as mock_settings:
        mock_settings.GROQ_API_KEY = ""
        mock_settings.GROQ_MODEL_FREE = "llama-3.1-8b-instant"
        mock_settings.GROQ_MODEL_PRO = "llama-3.3-70b-versatile"
        mock_settings.GROQ_TEMPERATURE = 0.3
        yield GroqService()


@pytest.fixture
def groq_with_key():
    with patch("app.services.groq_service.settings") as mock_settings:
        mock_settings.GROQ_API_KEY = "test-key-123"
        mock_settings.GROQ_MODEL_FREE = "llama-3.1-8b-instant"
        mock_settings.GROQ_MODEL_PRO = "llama-3.3-70b-versatile"
        mock_settings.GROQ_TEMPERATURE = 0.3
        with patch("app.services.groq_service.AsyncGroq"):
            yield GroqService()


class TestGroqServiceInit:
    def test_client_is_none_without_api_key(self, groq_no_key):
        assert groq_no_key.client is None

    def test_client_is_set_with_api_key(self, groq_with_key):
        assert groq_with_key.client is not None


class TestWeatherAlreadyMentioned:
    def test_returns_false_for_empty_history(self, groq_no_key):
        assert groq_no_key._weather_already_mentioned([]) is False

    def test_returns_false_for_none_history(self, groq_no_key):
        assert groq_no_key._weather_already_mentioned(None) is False

    def test_returns_false_when_no_weather_keywords(self, groq_no_key):
        history = [
            {"role": "user", "content": "What fertilizer for wheat?"},
            {"role": "assistant", "content": "Apply urea at sowing."},
        ]
        assert groq_no_key._weather_already_mentioned(history) is False

    def test_returns_true_when_temperature_mentioned(self, groq_no_key):
        history = [
            {"role": "assistant", "content": "Current temperature is 28°C with high humidity."},
        ]
        assert groq_no_key._weather_already_mentioned(history) is True

    def test_returns_true_when_forecast_mentioned(self, groq_no_key):
        history = [
            {"role": "assistant", "content": "The 7-day forecast shows rainfall on Thursday."},
        ]
        assert groq_no_key._weather_already_mentioned(history) is True

    def test_only_checks_assistant_messages(self, groq_no_key):
        history = [
            {"role": "user", "content": "The temperature is really high today, 42°C!"},
        ]
        assert groq_no_key._weather_already_mentioned(history) is False


class TestMockResponse:
    @pytest.mark.asyncio
    async def test_returns_mock_when_no_client(self, groq_no_key):
        response = await groq_no_key.agricultural_query(
            query="What crops in Karnataka?",
            plan="free",
        )
        assert response.content
        assert response.model
        assert response.latency_ms >= 0


class TestLanguageInstruction:
    def test_non_english_adds_explicit_instruction(self):
        from app.services.groq_service import GroqService
        msg = GroqService._build_user_message(None, query="Best crop for Punjab?", language="hi")
        assert "Respond entirely in Hindi" in msg

    def test_english_adds_no_instruction(self):
        from app.services.groq_service import GroqService
        msg = GroqService._build_user_message(None, query="Best crop for Punjab?", language="en")
        assert "Respond entirely" not in msg


class TestModelSelection:
    """Retired-model handling and per-tier reasoning options (no network)."""

    def _svc(self):
        from unittest.mock import AsyncMock, MagicMock
        from app.services.groq_service import GroqService
        svc = GroqService.__new__(GroqService)
        svc.model_free, svc.model_pro, svc.temperature = "openai/gpt-oss-20b", "openai/gpt-oss-120b", 0.3
        svc.models = {"free": "openai/gpt-oss-20b", "fasal": "openai/gpt-oss-120b",
                      "vriddhi": "openai/gpt-oss-120b", "samriddhi": "qwen/qwen3.8-27b"}
        completion = MagicMock()
        completion.choices = [MagicMock(message=MagicMock(content="Use 120 kg N/ha."), finish_reason="stop")]
        completion.model, completion.usage = "m", MagicMock(prompt_tokens=1, completion_tokens=1, total_tokens=2)
        svc.client = MagicMock()
        svc.client.chat.completions.create = AsyncMock(return_value=completion)
        return svc

    @pytest.mark.asyncio
    async def test_retired_model_is_replaced_at_startup(self):
        from unittest.mock import AsyncMock, MagicMock
        svc = self._svc()
        svc.models["free"] = "llama-3.1-8b-instant"
        svc.client.models.list = AsyncMock(return_value=MagicMock(
            data=[MagicMock(id="openai/gpt-oss-120b"), MagicMock(id="openai/gpt-oss-20b")]))
        await svc.verify_models()
        assert svc.models["free"] == "openai/gpt-oss-120b"
        assert svc.models["samriddhi"] == "openai/gpt-oss-120b"  # qwen not in the list either
        assert svc.models["fasal"] == "openai/gpt-oss-120b"

    @pytest.mark.asyncio
    async def test_vriddhi_reasons_harder_than_fasal(self):
        svc = self._svc()
        await svc.agricultural_query("wheat schedule?", plan="pro", model_id="fasal")
        fasal = svc.client.chat.completions.create.call_args.kwargs
        await svc.agricultural_query("wheat schedule?", plan="pro", model_id="vriddhi")
        vriddhi = svc.client.chat.completions.create.call_args.kwargs
        assert fasal["reasoning_effort"] == "low" and vriddhi["reasoning_effort"] == "high"
        assert fasal["include_reasoning"] is False
        assert vriddhi["max_tokens"] > fasal["max_tokens"]

    @pytest.mark.asyncio
    async def test_free_plan_ignores_pro_model_id(self):
        svc = self._svc()
        await svc.agricultural_query("hi there farmer", plan="free", model_id="vriddhi")
        assert svc.client.chat.completions.create.call_args.kwargs["model"] == "openai/gpt-oss-20b"

    @pytest.mark.asyncio
    async def test_rejected_reasoning_option_retries_without_it(self):
        import httpx
        from unittest.mock import AsyncMock
        from groq import BadRequestError
        svc = self._svc()
        ok = svc.client.chat.completions.create.return_value
        err = BadRequestError("bad param", response=httpx.Response(400, request=httpx.Request("POST", "http://x")), body=None)
        svc.client.chat.completions.create = AsyncMock(side_effect=[err, ok])
        r = await svc.agricultural_query("rice tips please now", plan="pro", model_id="samriddhi")
        assert r.content == "Use 120 kg N/ha."
        assert "reasoning_format" not in svc.client.chat.completions.create.call_args.kwargs

    @pytest.mark.asyncio
    async def test_empty_answer_raises(self):
        svc = self._svc()
        svc.client.chat.completions.create.return_value.choices[0].message.content = ""
        with pytest.raises(RuntimeError):
            await svc.agricultural_query("cotton pests in guntur", plan="free")
