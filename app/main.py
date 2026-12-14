import logging
import time
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app.config import settings
from app.ai_service import generate_reply
from app.agents import AGENTS, COMMAND_TO_AGENT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("zehn-ai")

if not settings.bot_token:
    raise RuntimeError("BOT_TOKEN environment variable is required")

bot = Bot(token=settings.bot_token)
dp = Dispatcher()
user_agents: dict[int, str] = {}
last_message_at: dict[int, float] = {}
COOLDOWN_SECONDS = 2.0

@dp.message(CommandStart())
async def start_handler(message: Message):
    user_agents[message.from_user.id] = "manager"
    await message.answer(
        "Салом! Ман ZEHN AI ҳастам. 🤖\n"
        "Ёрдамчии зеҳни сунъӣ бо мутахассисони гуногун.\n\n"
        "/agents — рӯйхати мутахассисон\n"
        "/developer — барномасоз\n"
        "/designer — дизайнер\n"
        "/marketer — маркетолог\n"
        "/video — созандаи видео\n"
        "/manager — ёрдамчии умумӣ\n\n"
        "Саволатро навис."
    )

@dp.message(Command("agents"))
async def agents_handler(message: Message):
    await message.answer(
        "Мутахассисони ZEHN AI:\n"
        "👨‍💻 /developer — барномасоз\n"
        "🎨 /designer — дизайнер\n"
        "📈 /marketer — маркетолог\n"
        "🎬 /video — AI Video Creator\n"
        "🧠 /manager — ёрдамчии умумӣ"
    )

@dp.message(Command("manager"))
async def manager_handler(message: Message):
    user_agents[message.from_user.id] = "manager"
    await message.answer("🧠 Режими Manager фаъол шуд.")

@dp.message(Command("developer"))
@dp.message(Command("designer"))
@dp.message(Command("marketer"))
@dp.message(Command("video"))
async def specialist_handler(message: Message):
    command = message.text.split()[0].lstrip("/").split("@")[0]
    agent_key = COMMAND_TO_AGENT.get(command, "manager")
    user_agents[message.from_user.id] = agent_key
    await message.answer(f"Режими {AGENTS[agent_key]['title']} фаъол шуд.")

@dp.message(F.text)
async def chat_handler(message: Message):
    user_id = message.from_user.id
    now = time.monotonic()
    if now - last_message_at.get(user_id, 0) < COOLDOWN_SECONDS:
        await message.answer("Лутфан 2 сония интизор шав.")
        return
    last_message_at[user_id] = now

    await bot.send_chat_action(message.chat.id, "typing")
    answer = await generate_reply(message.text, user_agents.get(user_id, "manager"))
    for offset in range(0, len(answer), 4000):
        await message.answer(answer[offset:offset + 4000])

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.webhook_url:
        await bot.set_webhook(
            url=f"{settings.webhook_url}/telegram/webhook",
            secret_token=settings.webhook_secret or None,
            allowed_updates=dp.resolve_used_update_types(),
        )
        logger.info("Telegram webhook configured")
    yield
    await bot.session.close()

app = FastAPI(title="ZEHN AI", version="0.1.0", lifespan=lifespan)

@app.get("/")
async def root():
    return {"name": "ZEHN AI", "status": "running"}

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    if settings.webhook_secret and x_telegram_bot_api_secret_token != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")
    try:
        payload = await request.json()
        update = Update.model_validate(payload, context={"bot": bot})
        await dp.feed_update(bot, update)
    except Exception:
        logger.exception("Telegram update processing failed")
        return JSONResponse(status_code=200, content={"ok": False})
    return {"ok": True}
