import asyncio
import random
from aiogram import Bot, Dispatcher, F, types
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    CallbackQuery,
    BotCommand,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

API_TOKEN = '8037432465:AAELqZNHIKcGdiEuI0v626glRLj8fkFfoq4'

bot = Bot(
    token=API_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher(storage=MemoryStorage())

emojis_default = ["😎", "🤖", "🐶", "🐱", "🐸", "🦊", "🐵", "🐰"]
emojis = emojis_default.copy()

players = []
player_index = 0
last_names = []
rethrow_rule = "reroll"
current_reroll_count = 0
MAX_REROLL = 3

class GameStates(StatesGroup):
    choosing_player_count = State()
    choosing_doubles_rule = State()
    entering_names = State()


async def set_bot_commands():
    commands = [
        BotCommand(command="start", description="Начать новую игру"),
        BotCommand(command="stop", description="Остановить игру / начать заново"),
    ]
    await bot.set_my_commands(commands)


@dp.message(F.text == "/start")
async def cmd_start(message: Message, state: FSMContext):
    global players, player_index, emojis, last_names
    players = []
    player_index = 0
    emojis = emojis_default.copy()
    last_names = []

    builder = InlineKeyboardBuilder()
    for i in range(1, 9):
        builder.button(text=str(i), callback_data=f"players:{i}")
    await message.answer("🎮 <b>Сколько будет игроков?</b>", reply_markup=builder.as_markup())
    await state.set_state(GameStates.choosing_player_count)


@dp.callback_query(F.data.startswith("players:"), GameStates.choosing_player_count)
async def handle_player_count(callback: CallbackQuery, state: FSMContext):
    count = int(callback.data.split(":")[1])
    await state.update_data(player_count=count)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎲 Игрок бросает снова (до 3 раз)", callback_data="rule:reroll")],
        [InlineKeyboardButton(text="⏭️ Ход переходит к следующему", callback_data="rule:skip")]
    ])
    await callback.message.answer("⚙️ <b>Что делать при дубле?</b>", reply_markup=kb)
    await state.set_state(GameStates.choosing_doubles_rule)


@dp.callback_query(F.data.startswith("rule:"), GameStates.choosing_doubles_rule)
async def handle_doubles_rule(callback: CallbackQuery, state: FSMContext):
    global rethrow_rule
    rethrow_rule = callback.data.split(":")[1]
    await callback.message.answer("✅ Правило выбрано.")
    data = await state.get_data()
    await state.update_data(current_index=0)
    await callback.message.answer("Введите имя игрока 1:")
    await state.set_state(GameStates.entering_names)


@dp.message(GameStates.entering_names)
async def collect_names(message: Message, state: FSMContext):
    global last_names
    data = await state.get_data()
    name = message.text
    emoji = random.choice(emojis)
    emojis.remove(emoji)
    players.append({"name": name, "emoji": emoji})
    last_names.append(name)

    current_index = data['current_index'] + 1
    if current_index < data['player_count']:
        await state.update_data(current_index=current_index)
        await message.answer(f"Введите имя игрока {current_index + 1}:")
    else:
        await state.clear()
        text = "\n".join(f"{p['name']} {p['emoji']}" for p in players)
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎯 Кто будет кидать первым?", callback_data="choose_first")]
        ])
        await message.answer(f"✅ Игроки:\n{text}", reply_markup=kb)


@dp.message(F.text == "/stop")
async def stop_game(message: Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔁 Играть с теми же игроками", callback_data="replay_same")],
        [InlineKeyboardButton(text="🆕 Ввести новых игроков", callback_data="restart_new")]
    ])
    await message.answer("⛔ <b>Игра остановлена.</b>\nЧто хотите сделать?", reply_markup=kb)


@dp.callback_query(F.data == "restart_new")
async def restart_new(callback: CallbackQuery, state: FSMContext):
    await cmd_start(callback.message, state)


@dp.callback_query(F.data == "replay_same")
async def replay_same(callback: CallbackQuery):
    global players, player_index
    if not players:
        await callback.message.answer("❌ Список игроков пуст. Нажмите /start.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎯 Случайный выбор", callback_data="choose_first")],
        *[[InlineKeyboardButton(text=f"{p['name']} {p['emoji']}", callback_data=f"first:{i}")] for i, p in enumerate(players)]
    ])
    await callback.message.answer("Кто будет кидать первым?", reply_markup=kb)


@dp.callback_query(F.data.startswith("first:"))
async def choose_specific_first(callback: CallbackQuery):
    global player_index, current_reroll_count
    player_index = int(callback.data.split(":")[1])
    current_reroll_count = 0
    player = players[player_index]
    await callback.message.answer(f"🎲 Первым будет кидать: <b>{player['name']}</b> {player['emoji']}")
    await prompt_roll(callback.message.chat.id)


@dp.callback_query(F.data == "choose_first")
async def choose_first(callback: CallbackQuery):
    global player_index, current_reroll_count
    player_index = random.randint(0, len(players) - 1)
    current_reroll_count = 0
    player = players[player_index]
    await callback.message.answer(f"🎲 Первым будет кидать: <b>{player['name']}</b> {player['emoji']}")
    await prompt_roll(callback.message.chat.id)


@dp.callback_query(F.data == "roll")
async def handle_roll(callback: CallbackQuery):
    await roll_dice(callback.message.chat.id)


async def roll_dice(chat_id: int):
    global player_index, current_reroll_count
    player = players[player_index]
    die1 = random.randint(1, 6)
    die2 = random.randint(1, 6)
    total = die1 + die2

    await bot.send_message(
        chat_id,
        f"<b>{player['name']}</b> {player['emoji']} бросает 🎲:\n<b>{die1}</b> и <b>{die2}</b> (сумма: <b>{total}</b>)"
    )

    if die1 == die2:
        if rethrow_rule == "skip":
            await bot.send_message(chat_id, "⏭️ Дубль! Ход переходит к следующему игроку.")
            player_index = (player_index + 1) % len(players)
            current_reroll_count = 0
            await prompt_roll(chat_id)
        else:
            current_reroll_count += 1
            if current_reroll_count < MAX_REROLL:
                await bot.send_message(chat_id, f"🎉 Дубль! <b>{player['name']}</b> бросает снова. (попытка {current_reroll_count + 1} из {MAX_REROLL})")
                await prompt_roll(chat_id, same_player=True)
            else:
                await bot.send_message(chat_id, f"🚫 Достигнут лимит повторов ({MAX_REROLL}). Переход хода.")
                current_reroll_count = 0
                player_index = (player_index + 1) % len(players)
                await prompt_roll(chat_id)
    else:
        current_reroll_count = 0
        player_index = (player_index + 1) % len(players)
        await prompt_roll(chat_id)


async def prompt_roll(chat_id: int, same_player: bool = False):
    player = players[player_index]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎲 Бросить кости", callback_data="roll")]
    ])
    await bot.send_message(chat_id, f"➡️ Ходит: <b>{player['name']}</b> {player['emoji']}", reply_markup=kb)


async def main():
    print("✅ Бот запущен. Нажмите Ctrl+C для остановки.")
    await bot.delete_webhook(drop_pending_updates=True)
    await set_bot_commands()

    # 📝 Установка описания бота
    await bot.set_my_description(
        "Бот для броска кубиков 🎲 между игроками.\n"
        "🔢 Выбор количества игроков\n"
        "📝 Ввод имён\n"
        "⚙️ Настройка правила для дублей\n"
        "🎯 Выбор первого игрока\n"
        "🎲 Броски с подсказками"
    )
    await bot.set_my_short_description("Бот для игры с кубиками 🎲")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
