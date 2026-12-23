import pytest

from api.chat import ChatStreamer
from api.chat._stream import (
    AnthropicChatStreamer,
    AzureChatStreamer,
    BedrockChatStreamer,
    DashScopeChatStreamer,
    GoogleGenerativeChatStreamer,
    LiteLLMChatStreamer,
    OllamaChatStreamer,
    OpenAIChatStreamer,
    OpenRouterChatStreamer,
)


@pytest.mark.parametrize(
    "provider, expected",
    [
        ("ollama", OllamaChatStreamer),
        ("openrouter", OpenRouterChatStreamer),
        ("openai", OpenAIChatStreamer),
        ("azure", AzureChatStreamer),
        ("bedrock", BedrockChatStreamer),
        ("dashscope", DashScopeChatStreamer),
        ("google", GoogleGenerativeChatStreamer),
        ("litellm", LiteLLMChatStreamer),
        ("anthropic", AnthropicChatStreamer),
    ],
)
def test_every_provider_is_registered(provider, expected):
    assert ChatStreamer._registry[provider] is expected


@pytest.mark.parametrize(
    "provider, expected",
    [
        ("ollama", OllamaChatStreamer),
        ("openrouter", OpenRouterChatStreamer),
        ("openai", OpenAIChatStreamer),
        ("azure", AzureChatStreamer),
        ("bedrock", BedrockChatStreamer),
        ("dashscope", DashScopeChatStreamer),
        ("google", GoogleGenerativeChatStreamer),
        ("litellm", LiteLLMChatStreamer),
        ("anthropic", AnthropicChatStreamer),
    ],
)
def test_create_returns_correct_subclass(monkeypatch, provider, expected):
    monkeypatch.setattr(expected, "__init__", lambda self, **kw: None)
    s = ChatStreamer.create(provider=provider, model="m", model_config={"model": "m"})
    assert isinstance(s, expected)


def test_create_unknown_provider_raises():
    with pytest.raises(RuntimeError, match="not registered"):
        ChatStreamer.create(provider="nope", model=None, model_config={})


@pytest.mark.asyncio
async def test_google_stream_skips_chunk_without_parts():
    from google.generativeai import protos
    from google.generativeai.types.generation_types import GenerateContentResponse

    def chunk(text, finish_reason):
        parts = [protos.Part(text=text)] if text else []
        return GenerateContentResponse.from_response(
            protos.GenerateContentResponse(
                candidates=[
                    protos.Candidate(
                        content=protos.Content(parts=parts, role="model"),
                        finish_reason=finish_reason,
                    )
                ]
            )
        )

    class FakeModel:
        async def generate_content_async(self, prompt, stream):
            async def gen():
                yield chunk("Hello", protos.Candidate.FinishReason.FINISH_REASON_UNSPECIFIED)
                yield chunk(None, protos.Candidate.FinishReason.MAX_TOKENS)

            return gen()

    streamer = GoogleGenerativeChatStreamer.__new__(GoogleGenerativeChatStreamer)
    streamer.client = FakeModel()

    assert [t async for t in streamer.respond_stream("hi")] == ["Hello"]


@pytest.mark.asyncio
async def test_openai_stream_uses_base_url_and_chat_completions(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:9999/v1")

    streamer = OpenAIChatStreamer(
        model="deepseek-v4", model_config={"temperature": 0.7, "top_p": 0.8}
    )
    assert streamer.client.base_url == "http://127.0.0.1:9999/v1"

    captured = {}

    class FakeCompletions:
        async def create(self, **kwargs):
            captured.update(kwargs)

            async def gen():
                for text in ("Hello", " world", None):
                    yield SimpleNamespace(
                        choices=[SimpleNamespace(delta=SimpleNamespace(content=text))]
                    )

            return gen()

    class FakeAsyncClient:
        chat = SimpleNamespace(completions=FakeCompletions())

    streamer.client.async_client = FakeAsyncClient()

    assert [t async for t in streamer.respond_stream("hi")] == ["Hello", " world"]
    assert captured["model"] == "deepseek-v4"
    assert captured["messages"] == [{"role": "user", "content": "hi"}]
    assert captured["stream"] is True
    assert captured["temperature"] == 0.7
    assert captured["top_p"] == 0.8
