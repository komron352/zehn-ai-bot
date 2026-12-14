from openai import AsyncOpenAI
from app.config import settings
from app.agents import AGENTS

_client = None

def get_client():
    global _client
    if not settings.ai_api_key:
        return None
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.ai_api_key,
            base_url=settings.ai_base_url or None,
        )
    return _client

async def generate_reply(user_text: str, agent_key: str = "manager") -> str:
    client = get_client()
    if client is None:
        return (
            "AI ҳоло танзим нашудааст. Дар Render параметрҳои AI_API_KEY ва AI_MODEL-ро илова кун.\n"
            "AI is not configured. Add AI_API_KEY and AI_MODEL in Render Environment."
        )

    agent = AGENTS.get(agent_key, AGENTS["manager"])
    try:
        result = await client.chat.completions.create(
            model=settings.ai_model,
            messages=[
                {"role": "system", "content": agent["prompt"]},
                {"role": "user", "content": user_text},
            ],
            temperature=0.7,
        )
        answer = result.choices[0].message.content
        return answer.strip() if answer else "Ҷавоб омода нашуд. Бори дигар кӯшиш кун."
    except Exception:
        return "Хатогии пайвастшавӣ ба AI. API key, model ва base URL-ро санҷ."
