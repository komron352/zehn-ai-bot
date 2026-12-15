import hashlib
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    MenuButtonWebApp, Message, Update, WebAppInfo,
)
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import settings
from app.ai_service import generate_reply
from app.agents import AGENTS, COMMAND_TO_AGENT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("zehn-ai")

if not settings.bot_token:
    raise RuntimeError("BOT_TOKEN environment variable is required")

CHANNEL = "@gapcutai"
CHANNEL_URL = "https://t.me/gapcutai"
bot = Bot(token=settings.bot_token)
dp = Dispatcher()
user_agents: dict[int, str] = {}
last_message_at: dict[int, float] = {}
api_last_message_at: dict[int, float] = {}
COOLDOWN_SECONDS = 2.0

def membership_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Подписаться на канал GAPCUT AI", url=CHANNEL_URL)],
        [InlineKeyboardButton(text="✅ Я подписался — Проверить", callback_data="check_subscription")],
    ])

def app_keyboard():
    if not settings.webapp_url:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✦ Открыть ZEHN AI", web_app=WebAppInfo(url=settings.webapp_url))
    ]])

async def is_subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL, user_id=user_id)
        if member.status in {"creator", "administrator", "member"}:
            return True
        return member.status == "restricted" and bool(getattr(member, "is_member", False))
    except Exception:
        logger.exception("Could not verify channel membership for user %s", user_id)
        return False

async def show_subscription_gate(message: Message):
    await message.answer(
        "🔐 Чтобы пользоваться ZEHN AI, подпишитесь на наш официальный канал.\n\n"
        "1. Откройте канал GAPCUT AI.\n"
        "2. Подпишитесь на канал.\n"
        "3. Нажмите «Я подписался — Проверить».",
        reply_markup=membership_keyboard(),
    )

async def require_subscription(message: Message) -> bool:
    if await is_subscribed(message.from_user.id):
        return True
    await show_subscription_gate(message)
    return False

async def send_welcome(message: Message):
    await message.answer(
        "Здравствуйте! Я ZEHN AI. ✦\n"
        "Ваше пространство для идей, программирования, дизайна, маркетинга и видео.\n\n"
        "Нажмите кнопку ниже, чтобы начать.",
        reply_markup=app_keyboard(),
    )

@dp.message(CommandStart())
async def start_handler(message: Message):
    user_agents[message.from_user.id] = "manager"
    if not await is_subscribed(message.from_user.id):
        await show_subscription_gate(message)
        return
    await send_welcome(message)

@dp.callback_query(F.data == "check_subscription")
async def check_subscription_callback(query: CallbackQuery):
    if not query.from_user:
        await query.answer("Корбар муайян нашуд.", show_alert=True)
        return
    if await is_subscribed(query.from_user.id):
        await query.answer("Обуна тасдиқ шуд! Хуш омадӣ.", show_alert=True)
        if query.message:
            try:
                await query.message.edit_text(
                    "✅ Обуна тасдиқ шуд! Акнун ZEHN AI барои ту фаъол аст.",
                    reply_markup=app_keyboard(),
                )
            except Exception:
                await query.message.answer("Хуш омадӣ ба ZEHN AI!", reply_markup=app_keyboard())
    else:
        await query.answer(
            "Ҳоло обуна ёфт нашуд. Ба канал обуна шав ва боз санҷ.",
            show_alert=True,
        )

@dp.message(Command("agents"))
async def agents_handler(message: Message):
    if not await require_subscription(message):
        return
    await message.answer(
        "Мутахассисони ZEHN AI:\n"
        "👨‍💻 /developer — барномасоз\n"
        "🎨 /designer — дизайнер\n"
        "📈 /marketer — маркетолог\n"
        "🎬 /video — AI Video Creator\n"
        "🧠 /manager — ёрдамчии умумӣ",
        reply_markup=app_keyboard(),
    )

@dp.message(Command("manager"))
async def manager_handler(message: Message):
    if not await require_subscription(message):
        return
    user_agents[message.from_user.id] = "manager"
    await message.answer("🧠 Режими Manager фаъол шуд.")

@dp.message(Command("developer"))
@dp.message(Command("designer"))
@dp.message(Command("marketer"))
@dp.message(Command("video"))
async def specialist_handler(message: Message):
    if not await require_subscription(message):
        return
    command = message.text.split()[0].lstrip("/").split("@")[0]
    agent_key = COMMAND_TO_AGENT.get(command, "manager")
    user_agents[message.from_user.id] = agent_key
    await message.answer(f"Режими {AGENTS[agent_key]['title']} фаъол шуд.")

@dp.message(F.text)
async def chat_handler(message: Message):
    if not await require_subscription(message):
        return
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

def validate_telegram_init_data(init_data: str) -> dict:
    if not init_data:
        raise HTTPException(status_code=401, detail="Telegram initData required")
    try:
        values = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = values.pop("hash", "")
        if not received_hash:
            raise ValueError("Missing hash")
        data_check_string = "\n".join(
            f"{key}={value}" for key, value in sorted(values.items())
        )
        secret_key = hmac.new(
            key=b"WebAppData", msg=settings.bot_token.encode(), digestmod=hashlib.sha256
        ).digest()
        calculated_hash = hmac.new(
            key=secret_key, msg=data_check_string.encode(), digestmod=hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(calculated_hash, received_hash):
            raise ValueError("Invalid signature")
        auth_date = int(values.get("auth_date", "0"))
        if time.time() - auth_date > 86400 or auth_date > time.time() + 60:
            raise ValueError("Expired initData")
        user = json.loads(values.get("user", "{}"))
        if not user.get("id"):
            raise ValueError("Missing Telegram user")
        return user
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid Telegram initData")

class MiniAppRequest(BaseModel):
    init_data: str = Field(min_length=1)

class MiniAppChatRequest(MiniAppRequest):
    message: str = Field(min_length=1, max_length=6000)
    agent: str = "manager"

async def require_webapp_member(init_data: str) -> dict:
    user = validate_telegram_init_data(init_data)
    if not await is_subscribed(int(user["id"])):
        raise HTTPException(status_code=403, detail="Барои истифода аввал ба @gapcutai обуна шав.")
    return user

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.webhook_url:
        await bot.set_webhook(
            url=f"{settings.webhook_url}/telegram/webhook",
            secret_token=settings.webhook_secret or None,
            allowed_updates=dp.resolve_used_update_types(),
        )
        if settings.webapp_url:
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="ZEHN AI", web_app=WebAppInfo(url=settings.webapp_url)
                )
            )
        logger.info("Telegram webhook and Mini App menu configured")
    yield
    await bot.session.close()

app = FastAPI(title="ZEHN AI", version="0.3.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")

@app.get("/")
async def root():
    return {"name": "ZEHN AI", "status": "running", "mini_app": "/app"}

@app.get("/app")
async def mini_app():
    from fastapi.responses import FileResponse
    return FileResponse("app/static/index.html", headers={"Cache-Control":"no-store, no-cache, must-revalidate, max-age=0","Pragma":"no-cache","Expires":"0"})

@app.get("/health")
@app.head("/health")
async def health():
    return {"status": "ok"}

@app.get("/api/agents")
async def list_agents():
    return [{"id": key, "title": value["title"]} for key, value in AGENTS.items()]

@app.post("/api/subscription")
async def mini_app_subscription(payload: MiniAppRequest):
    user = validate_telegram_init_data(payload.init_data)
    return {"subscribed": await is_subscribed(int(user["id"])), "channel": CHANNEL_URL}

@app.post("/api/chat")
async def mini_app_chat(payload: MiniAppChatRequest):
    user = await require_webapp_member(payload.init_data)
    user_id = int(user["id"])
    now = time.monotonic()
    if now - api_last_message_at.get(user_id, 0) < COOLDOWN_SECONDS:
        raise HTTPException(status_code=429, detail="Лутфан каме интизор шав.")
    api_last_message_at[user_id] = now
    agent_key = payload.agent if payload.agent in AGENTS else "manager"
    answer = await generate_reply(payload.message, agent_key)
    return {"reply": answer, "agent": agent_key}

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
