#!/usr/bin/env python3
"""
LUMINIX GPT TRADES (QUOTEX)
Complete Trading Bot with MTG System
"""

import json
import os
import re
import asyncio
import random
from datetime import datetime, date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters, ConversationHandler
)

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN = "6794284050:AAFAB-u1kFMelWVayL6jw3JJ3iXrvdUzq_w"
BOT_USERNAME = "IRTIZA01"
BOT_PASSWORD = "22-07-2007"
PKR_RATE = 280
BASE_STAKE = 1.0
DAILY_LOSS_LIMIT = 50.0
DATA_FILE = "luminix_data.json"

# ─── STATES ───────────────────────────────────────────────────────────────────
(
    LOGIN_USER, LOGIN_PASS,
    SET_CAPITAL,
    MAIN_MENU,
    PASTE_SIGNALS,
    AWAIT_PAYOUT,
    AWAIT_RESULT,
    MANUAL_STAKE,
    MANUAL_PAYOUT,
    MANUAL_RESULT,
) = range(10)

# ─── MOTIVATIONAL QUOTES ──────────────────────────────────────────────────────
MORNING_QUOTES = [
    "🌅 Every day is a new opportunity to grow your account! Stay focused, stay disciplined!",
    "🔥 The market rewards patience and punishes revenge! Trade smart today!",
    "💪 Consistency beats intensity! Follow the signals, trust the system!",
    "🎯 One trade at a time! Stay calm, stay profitable!",
    "🚀 Today is your day! Stick to the plan and let the profits come!",
    "⚡ Discipline is the bridge between goals and accomplishment! Let's go!",
    "🌟 Small gains every day = Big profits every month! Stay consistent!",
]

LOSS_QUOTES = [
    "😤 Loss happens to every trader! The key is to NEVER revenge trade! Stay calm!",
    "🧘 Take a breath! One loss doesn't define your day. Stick to the system!",
    "💡 Smart traders lose sometimes. Stupid traders revenge trade. Be smart!",
    "🛑 STOP! Revenge trading will destroy your account. Trust the MTG system!",
    "🔄 Reset your mind, not your discipline! Next trade will recover this!",
]

WIN_QUOTES = [
    "✅ Great win! Stay humble, stay focused! Next signal incoming!",
    "💰 Money in the bag! Don't get overconfident, stick to base stake!",
    "🎉 Win! The system is working! Keep going, one trade at a time!",
]

# ─── DATA MANAGEMENT ──────────────────────────────────────────────────────────
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {}

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

def get_user_data(user_id):
    data = load_data()
    uid = str(user_id)
    if uid not in data:
        data[uid] = {
            "authenticated": False,
            "capital": None,
            "day_start_capital": None,
            "current_capital": None,
            "mtg_level": 0,
            "mtg_losses": [],
            "signals": [],
            "signal_index": 0,
            "trades": [],
            "holiday": False,
            "last_date": None,
            "current_payout": None,
            "awaiting_signal_result": False,
            "awaiting_manual": False,
            "current_signal": None,
        }
        save_data(data)
    return data[uid]

def update_user_data(user_id, updates):
    data = load_data()
    uid = str(user_id)
    if uid not in data:
        get_user_data(user_id)
        data = load_data()
    data[uid].update(updates)
    save_data(data)

# ─── CALCULATIONS ─────────────────────────────────────────────────────────────
def calculate_mtg_stake(level, payout_pct, base=1.0):
    """Calculate stake needed at each MTG level to recover all losses + profit"""
    payout = payout_pct / 100
    stakes = [base]
    for i in range(1, level + 1):
        total_lost = sum(stakes)
        # Need to recover total_lost + make base profit
        next_stake = (total_lost + base) / payout
        stakes.append(round(next_stake, 2))
    return stakes

def get_current_stake(mtg_level, payout_pct):
    stakes = calculate_mtg_stake(mtg_level, payout_pct)
    return stakes[mtg_level]

def usd_pkr(amount):
    return round(amount * PKR_RATE, 0)

def today_str():
    return date.today().strftime("%d %B %Y")

def day_str():
    return datetime.now().strftime("%A")

def get_daily_loss(trades):
    today = date.today().isoformat()
    daily_pnl = sum(t["pnl"] for t in trades if t.get("date") == today)
    return daily_pnl

# ─── KEYBOARDS ────────────────────────────────────────────────────────────────
def main_keyboard():
    keyboard = [
        [KeyboardButton("📋 Paste Signals"), KeyboardButton("✍️ Manual Trade")],
        [KeyboardButton("💰 Balance"), KeyboardButton("📊 Daily Report")],
        [KeyboardButton("🏖️ Holiday Mode"), KeyboardButton("🔄 Reset Session")],
        [KeyboardButton("⚙️ Settings"), KeyboardButton("❓ Help")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

def win_loss_keyboard():
    keyboard = [
        [InlineKeyboardButton("✅ WIN", callback_data="result_win"),
         InlineKeyboardButton("❌ LOSS", callback_data="result_loss")]
    ]
    return InlineKeyboardMarkup(keyboard)

# ─── PARSE SIGNALS ────────────────────────────────────────────────────────────
def parse_signals(text):
    signals = []
    pattern = r'(\d{1,2}[:.]\d{2})\s*,?\s*([A-Z]{3,}[-_]?[A-Z]*(?:-OTC)?)\s*,?\s*(UP|DOWN|CALL|PUT)'
    matches = re.findall(pattern, text.upper())
    for match in matches:
        time_str, pair, direction = match
        time_str = time_str.replace(".", ":")
        signals.append({
            "time": time_str,
            "pair": pair,
            "direction": "UP" if direction in ["UP", "CALL"] else "DOWN"
        })
    return signals

# ─── HANDLERS ─────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ud = get_user_data(update.effective_user.id)
    if ud.get("authenticated"):
        await show_main_menu(update, context)
        return MAIN_MENU

    await update.message.reply_text(
        "🔐 *LUMINIX GPT TRADES (QUOTEX)*\n\n"
        "Welcome! Please login to continue.\n\n"
        "Enter your *Username*:",
        parse_mode="Markdown"
    )
    return LOGIN_USER

async def login_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.strip()
    if username == BOT_USERNAME:
        context.user_data["temp_user"] = username
        await update.message.reply_text("Enter your *Password*:", parse_mode="Markdown")
        return LOGIN_PASS
    else:
        await update.message.reply_text("❌ Wrong username! Try again:")
        return LOGIN_USER

async def login_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    password = update.message.text.strip()
    if password == BOT_PASSWORD:
        uid = update.effective_user.id
        update_user_data(uid, {"authenticated": True})
        ud = get_user_data(uid)

        # Check if first time
        if ud.get("capital") is None:
            await update.message.reply_text(
                "✅ *Login Successful!*\n\n"
                "Welcome to *LUMINIX GPT TRADES* 🚀\n\n"
                "First time setup!\n"
                "💰 Enter your *Starting Capital* in USD (e.g. 100):",
                parse_mode="Markdown"
            )
            return SET_CAPITAL
        else:
            await show_main_menu(update, context)
            return MAIN_MENU
    else:
        await update.message.reply_text("❌ Wrong password! Try again:")
        return LOGIN_PASS

async def set_capital(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        capital = float(update.message.text.strip().replace("$", ""))
        uid = update.effective_user.id
        update_user_data(uid, {
            "capital": capital,
            "current_capital": capital,
            "day_start_capital": capital,
            "last_date": date.today().isoformat()
        })
        await update.message.reply_text(
            f"✅ *Capital Set!*\n\n"
            f"💰 Starting Capital: *${capital:.2f}* ({usd_pkr(capital):,.0f} PKR)\n\n"
            f"This will never be asked again!\n"
            f"Capital auto-carries forward every day! ✅",
            parse_mode="Markdown"
        )
        await show_main_menu(update, context)
        return MAIN_MENU
    except:
        await update.message.reply_text("❌ Invalid amount! Enter numbers only (e.g. 100):")
        return SET_CAPITAL

async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)

    # Daily reset check
    today = date.today().isoformat()
    if ud.get("last_date") != today:
        update_user_data(uid, {
            "day_start_capital": ud.get("current_capital", ud.get("capital")),
            "last_date": today,
            "trades": [],
            "signals": [],
            "signal_index": 0,
            "mtg_level": 0,
            "mtg_losses": [],
        })
        ud = get_user_data(uid)

    quote = random.choice(MORNING_QUOTES)
    capital = ud.get("current_capital", ud.get("capital", 0))

    msg = (
        f"🌅 *Good Morning, Irtiza!*\n"
        f"📅 {day_str()}, {today_str()}\n\n"
        f"{quote}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 *Today's Capital:* ${capital:.2f}\n"
        f"🇵🇰 *PKR:* {usd_pkr(capital):,.0f}\n"
        f"🛑 *Loss Limit:* ${DAILY_LOSS_LIMIT} ({usd_pkr(DAILY_LOSS_LIMIT):,.0f} PKR)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"What would you like to do?"
    )

    if update.callback_query:
        await update.callback_query.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard())
    else:
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard())

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    uid = update.effective_user.id
    ud = get_user_data(uid)

    if not ud.get("authenticated"):
        await start(update, context)
        return LOGIN_USER

    # Handle payout input
    if context.user_data.get("awaiting_payout"):
        return await handle_payout_input(update, context, text)

    # Handle manual stake
    if context.user_data.get("awaiting_manual_stake"):
        return await handle_manual_stake(update, context, text)

    # Handle manual payout
    if context.user_data.get("awaiting_manual_payout"):
        return await handle_manual_payout(update, context, text)

    if text == "📋 Paste Signals":
        await update.message.reply_text(
            "📋 *Paste your signal list below:*\n\n"
            "Format example:\n"
            "`08.35, USDMXN-OTC, UP`\n"
            "`08.36, USDMXN-OTC, UP`\n\n"
            "Paste all signals now 👇",
            parse_mode="Markdown"
        )
        context.user_data["awaiting_signals"] = True
        return MAIN_MENU

    elif context.user_data.get("awaiting_signals"):
        context.user_data["awaiting_signals"] = False
        return await handle_paste_signals(update, context, text)

    elif text == "✍️ Manual Trade":
        await update.message.reply_text(
            "✍️ *Manual Trade*\n\n"
            "Enter your stake amount in USD (e.g. 2):",
            parse_mode="Markdown"
        )
        context.user_data["awaiting_manual_stake"] = True
        return MAIN_MENU

    elif text == "💰 Balance":
        await show_balance(update, context)

    elif text == "📊 Daily Report":
        await show_daily_report(update, context)

    elif text == "🏖️ Holiday Mode":
        await toggle_holiday(update, context)

    elif text == "🔄 Reset Session":
        await reset_session(update, context)

    elif text == "⚙️ Settings":
        await show_settings(update, context)

    elif text == "❓ Help":
        await show_help(update, context)

    return MAIN_MENU

async def handle_paste_signals(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    uid = update.effective_user.id
    signals = parse_signals(text)

    if not signals:
        await update.message.reply_text(
            "❌ No valid signals found!\n\n"
            "Make sure format is:\n"
            "`08.35, USDMXN-OTC, UP`",
            parse_mode="Markdown"
        )
        return MAIN_MENU

    update_user_data(uid, {
        "signals": signals,
        "signal_index": 0
    })

    await update.message.reply_text(
        f"✅ *{len(signals)} Signals Loaded!*\n\n"
        f"📋 First signal: {signals[0]['time']} | {signals[0]['pair']} | {signals[0]['direction']}\n"
        f"📋 Last signal: {signals[-1]['time']} | {signals[-1]['pair']} | {signals[-1]['direction']}\n\n"
        f"Press *Next Signal* to start trading!",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("⚡ Next Signal", callback_data="next_signal")
        ]])
    )
    return MAIN_MENU

async def handle_payout_input(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    uid = update.effective_user.id
    ud = get_user_data(uid)

    try:
        payout = float(text.strip().replace("%", ""))
        if payout <= 0 or payout > 100:
            raise ValueError
    except:
        await update.message.reply_text("❌ Invalid payout! Enter number like 78 or 85:")
        return MAIN_MENU

    context.user_data["awaiting_payout"] = False
    update_user_data(uid, {"current_payout": payout})

    mtg_level = ud.get("mtg_level", 0)
    stake = get_current_stake(mtg_level, payout)
    win_profit = round(stake * payout / 100, 2)
    capital = ud.get("current_capital", 0)
    signal = ud.get("current_signal", {})

    level_names = ["L1", "MTG1", "MTG2", "T4", "T5", "T6", "T7", "T8"]
    level_name = level_names[mtg_level] if mtg_level < len(level_names) else f"T{mtg_level+1}"

    await update.message.reply_text(
        f"⚡ *TRADE NOW!*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🕐 Time: *{signal.get('time', 'N/A')}*\n"
        f"💱 Pair: *{signal.get('pair', 'N/A')}*\n"
        f"{'⬆️' if signal.get('direction') == 'UP' else '⬇️'} Direction: *{signal.get('direction', 'N/A')}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 Level: *{level_name}*\n"
        f"💰 Payout: *{payout}%*\n"
        f"🎯 Stake: *${stake:.2f}* ({usd_pkr(stake):,.0f} PKR)\n"
        f"✅ If Win: *+${win_profit:.2f}* (+{usd_pkr(win_profit):,.0f} PKR)\n"
        f"❌ If Loss: Next level stake\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💼 Balance: *${capital:.2f}* ({usd_pkr(capital):,.0f} PKR)\n\n"
        f"GO TRADE ON QUOTEX NOW! 🚀\n\n"
        f"Result?",
        parse_mode="Markdown",
        reply_markup=win_loss_keyboard()
    )
    context.user_data["current_stake"] = stake
    return MAIN_MENU

async def handle_manual_stake(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    try:
        stake = float(text.strip().replace("$", ""))
        context.user_data["awaiting_manual_stake"] = False
        context.user_data["manual_stake"] = stake
        context.user_data["awaiting_manual_payout"] = True
        await update.message.reply_text(
            f"💰 Stake: *${stake:.2f}*\n\n"
            f"Enter payout % for this trade:",
            parse_mode="Markdown"
        )
    except:
        await update.message.reply_text("❌ Invalid amount! Enter numbers only:")
    return MAIN_MENU

async def handle_manual_payout(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    try:
        payout = float(text.strip().replace("%", ""))
        stake = context.user_data.get("manual_stake", 1)
        win_profit = round(stake * payout / 100, 2)

        context.user_data["awaiting_manual_payout"] = False
        context.user_data["manual_payout"] = payout
        context.user_data["awaiting_manual_result"] = True

        await update.message.reply_text(
            f"✍️ *Manual Trade Summary*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 Stake: *${stake:.2f}* ({usd_pkr(stake):,.0f} PKR)\n"
            f"📊 Payout: *{payout}%*\n"
            f"✅ If Win: *+${win_profit:.2f}* (+{usd_pkr(win_profit):,.0f} PKR)\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"Result?",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ WIN", callback_data="manual_win"),
                InlineKeyboardButton("❌ LOSS", callback_data="manual_loss")
            ]])
        )
    except:
        await update.message.reply_text("❌ Invalid payout! Enter number like 78:")
    return MAIN_MENU

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = update.effective_user.id
    ud = get_user_data(uid)
    data = query.data

    if data == "next_signal":
        return await send_next_signal(update, context)

    elif data in ["result_win", "result_loss"]:
        return await handle_trade_result(update, context, data == "result_win", manual=False)

    elif data in ["manual_win", "manual_loss"]:
        return await handle_trade_result(update, context, data == "manual_win", manual=True)

async def send_next_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)

    signals = ud.get("signals", [])
    idx = ud.get("signal_index", 0)

    if idx >= len(signals):
        await update.callback_query.message.reply_text(
            "✅ *All signals completed for today!*\n\n"
            "Use /report for daily summary!",
            parse_mode="Markdown",
            reply_markup=main_keyboard()
        )
        return MAIN_MENU

    signal = signals[idx]
    update_user_data(uid, {
        "current_signal": signal,
        "signal_index": idx + 1
    })

    context.user_data["awaiting_payout"] = True

    await update.callback_query.message.reply_text(
        f"📡 *Signal #{idx + 1} of {len(signals)}*\n\n"
        f"🕐 Time: *{signal['time']}*\n"
        f"💱 Pair: *{signal['pair']}*\n"
        f"{'⬆️' if signal['direction'] == 'UP' else '⬇️'} Direction: *{signal['direction']}*\n\n"
        f"💰 What is current *payout %* on Quotex?",
        parse_mode="Markdown"
    )
    return MAIN_MENU

async def handle_trade_result(update: Update, context: ContextTypes.DEFAULT_TYPE, is_win: bool, manual: bool = False):
    uid = update.effective_user.id
    ud = get_user_data(uid)

    if manual:
        stake = context.user_data.get("manual_stake", 1)
        payout = context.user_data.get("manual_payout", 70)
        context.user_data["awaiting_manual_result"] = False
    else:
        stake = context.user_data.get("current_stake", 1)
        payout = ud.get("current_payout", 70)

    capital = ud.get("current_capital", 0)
    mtg_level = ud.get("mtg_level", 0)
    mtg_losses = ud.get("mtg_losses", [])
    trades = ud.get("trades", [])

    level_names = ["L1", "MTG1", "MTG2", "T4", "T5", "T6", "T7", "T8"]
    level_name = level_names[mtg_level] if mtg_level < len(level_names) else f"T{mtg_level+1}"

    if is_win:
        win_profit = round(stake * payout / 100, 2)
        # Recover MTG losses
        total_recovered = sum(mtg_losses)
        net_profit = round(win_profit - total_recovered + stake - stake, 2)
        # Actually: we get back stake + profit, and lost previous stakes
        actual_pnl = round(win_profit, 2) if mtg_level == 0 else round(stake * payout / 100 - sum(mtg_losses), 2)

        new_capital = round(capital + actual_pnl, 2)
        update_user_data(uid, {
            "current_capital": new_capital,
            "mtg_level": 0,
            "mtg_losses": [],
        })

        trade = {
            "type": "manual" if manual else "signal",
            "level": level_name,
            "stake": stake,
            "payout": payout,
            "result": "win",
            "pnl": actual_pnl,
            "date": date.today().isoformat()
        }
        trades.append(trade)
        update_user_data(uid, {"trades": trades})

        quote = random.choice(WIN_QUOTES)

        msg = (
            f"✅ *WIN at {level_name}!*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 Stake: ${stake:.2f}\n"
            f"📈 Profit: +${actual_pnl:.2f} (+{usd_pkr(actual_pnl):,.0f} PKR)\n"
            f"💼 Balance: *${new_capital:.2f}* ({usd_pkr(new_capital):,.0f} PKR)\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"MTG Reset to L1 ✅\n\n"
            f"{quote}"
        )

        keyboard = [[InlineKeyboardButton("⚡ Next Signal", callback_data="next_signal")]] if not manual else []
        reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else main_keyboard()

        await update.callback_query.message.reply_text(msg, parse_mode="Markdown", reply_markup=reply_markup)

    else:
        # Loss — go to next MTG level
        mtg_losses.append(stake)
        new_mtg_level = mtg_level + 1
        new_capital = round(capital - stake, 2)

        update_user_data(uid, {
            "current_capital": new_capital,
            "mtg_level": new_mtg_level,
            "mtg_losses": mtg_losses,
        })

        trade = {
            "type": "manual" if manual else "signal",
            "level": level_name,
            "stake": stake,
            "payout": payout,
            "result": "loss",
            "pnl": -stake,
            "date": date.today().isoformat()
        }
        trades.append(trade)
        update_user_data(uid, {"trades": trades})

        # Check daily loss limit
        daily_pnl = get_daily_loss(trades)
        if abs(daily_pnl) >= DAILY_LOSS_LIMIT and daily_pnl < 0:
            await update.callback_query.message.reply_text(
                f"🚨 *DAILY LOSS LIMIT REACHED!*\n\n"
                f"Loss Today: ${abs(daily_pnl):.2f} ({usd_pkr(abs(daily_pnl)):,.0f} PKR)\n\n"
                f"🛑 Trading STOPPED for today!\n"
                f"Come back tomorrow! 🌅\n\n"
                f"⚠️ DO NOT REVENGE TRADE!\n"
                f"The system will recover tomorrow!",
                parse_mode="Markdown",
                reply_markup=main_keyboard()
            )
            await show_daily_report_msg(update, context)
            return MAIN_MENU

        # Calculate next stake
        next_stake = get_current_stake(new_mtg_level, payout)
        next_win = round(next_stake * payout / 100, 2)
        next_level = level_names[new_mtg_level] if new_mtg_level < len(level_names) else f"T{new_mtg_level+1}"
        quote = random.choice(LOSS_QUOTES)

        msg = (
            f"❌ *LOSS at {level_name}*\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"💸 Lost: -${stake:.2f} (-{usd_pkr(stake):,.0f} PKR)\n"
            f"💼 Balance: *${new_capital:.2f}* ({usd_pkr(new_capital):,.0f} PKR)\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"🔄 MTG Level: *{next_level}*\n"
            f"💰 Next Stake: *${next_stake:.2f}* ({usd_pkr(next_stake):,.0f} PKR)\n"
            f"✅ If Next Win: +${next_win:.2f} (fully recovered!)\n"
            f"━━━━━━━━━━━━━━━━━━━━\n\n"
            f"{quote}"
        )

        keyboard = [[InlineKeyboardButton("⚡ Next Signal", callback_data="next_signal")]] if not manual else []
        reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else main_keyboard()

        await update.callback_query.message.reply_text(msg, parse_mode="Markdown", reply_markup=reply_markup)

    return MAIN_MENU

async def show_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)
    capital = ud.get("current_capital", 0)
    day_start = ud.get("day_start_capital", capital)
    daily_pnl = capital - day_start
    trades = ud.get("trades", [])
    today_trades = [t for t in trades if t.get("date") == date.today().isoformat()]
    wins = len([t for t in today_trades if t["result"] == "win"])
    losses = len([t for t in today_trades if t["result"] == "loss"])

    await update.message.reply_text(
        f"💰 *Current Balance*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💵 USD: *${capital:.2f}*\n"
        f"🇵🇰 PKR: *{usd_pkr(capital):,.0f}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📈 Today P&L: *{'+'if daily_pnl>=0 else ''}${daily_pnl:.2f}* ({usd_pkr(daily_pnl):,.0f} PKR)\n"
        f"✅ Wins: {wins} | ❌ Losses: {losses}\n"
        f"🎯 MTG Level: {ud.get('mtg_level', 0)}\n"
        f"━━━━━━━━━━━━━━━━━━━━",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def show_daily_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_daily_report_msg(update, context)

async def show_daily_report_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)
    trades = ud.get("trades", [])
    today = date.today().isoformat()
    today_trades = [t for t in trades if t.get("date") == today]

    capital = ud.get("current_capital", 0)
    day_start = ud.get("day_start_capital", capital)
    daily_pnl = capital - day_start

    wins = [t for t in today_trades if t["result"] == "win"]
    losses = [t for t in today_trades if t["result"] == "loss"]
    total = len(today_trades)
    win_rate = round(len(wins) / total * 100, 1) if total > 0 else 0

    # MTG breakdown
    level_names = ["L1", "MTG1", "MTG2", "T4", "T5", "T6", "T7", "T8"]
    level_counts = {}
    for t in wins:
        l = t.get("level", "L1")
        level_counts[l] = level_counts.get(l, 0) + 1

    mtg_text = "\n".join([f"  {l}: {c} wins" for l, c in level_counts.items()]) or "  No trades yet"

    signal_trades = len([t for t in today_trades if t["type"] == "signal"])
    manual_trades = len([t for t in today_trades if t["type"] == "manual"])

    emoji = "🏆" if daily_pnl >= 0 else "📉"

    msg = (
        f"📊 *DAILY REPORT*\n"
        f"📅 {day_str()}, {today_str()}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Start Capital: ${day_start:.2f} ({usd_pkr(day_start):,.0f} PKR)\n"
        f"💼 End Capital: ${capital:.2f} ({usd_pkr(capital):,.0f} PKR)\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 Total Trades: {total}\n"
        f"✅ Wins: {len(wins)}\n"
        f"❌ Losses: {len(losses)}\n"
        f"🎯 Win Rate: {win_rate}%\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📡 Signal Trades: {signal_trades}\n"
        f"✍️ Manual Trades: {manual_trades}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📈 MTG Breakdown:\n{mtg_text}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{'+'if daily_pnl>=0 else ''}💵 Profit/Loss: ${daily_pnl:.2f}\n"
        f"🇵🇰 PKR: {'+' if daily_pnl>=0 else ''}{usd_pkr(daily_pnl):,.0f}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"{emoji} {'Profitable Day!' if daily_pnl >= 0 else 'Tough Day — Tomorrow is better!'}"
    )

    if update.callback_query:
        await update.callback_query.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard())
    else:
        await update.message.reply_text(msg, parse_mode="Markdown", reply_markup=main_keyboard())

async def toggle_holiday(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)
    holiday = not ud.get("holiday", False)
    update_user_data(uid, {"holiday": holiday})

    if holiday:
        await update.message.reply_text(
            "🏖️ *Holiday Mode ON!*\n\n"
            "Bot is paused. No trade alerts.\n"
            "Enjoy your day! 😎\n\n"
            "Press 🏖️ Holiday Mode again to resume.",
            parse_mode="Markdown",
            reply_markup=main_keyboard()
        )
    else:
        await update.message.reply_text(
            "✅ *Holiday Mode OFF!*\n\n"
            "Bot is active again! Let's trade! 🚀",
            parse_mode="Markdown",
            reply_markup=main_keyboard()
        )

async def reset_session(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)
    capital = ud.get("current_capital", ud.get("capital", 0))

    update_user_data(uid, {
        "trades": [],
        "signals": [],
        "signal_index": 0,
        "mtg_level": 0,
        "mtg_losses": [],
        "day_start_capital": capital,
        "last_date": date.today().isoformat(),
    })
    context.user_data.clear()

    await update.message.reply_text(
        f"🔄 *Session Reset!*\n\n"
        f"💰 Capital: *${capital:.2f}* ({usd_pkr(capital):,.0f} PKR)\n"
        f"📋 Signals cleared\n"
        f"🎯 MTG reset to L1\n\n"
        f"Ready for new session! 🚀",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def show_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    ud = get_user_data(uid)

    await update.message.reply_text(
        f"⚙️ *Current Settings*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 Capital: ${ud.get('current_capital', 0):.2f}\n"
        f"🎯 Base Stake: ${BASE_STAKE}\n"
        f"🛑 Daily Loss Limit: ${DAILY_LOSS_LIMIT}\n"
        f"🇵🇰 PKR Rate: {PKR_RATE}\n"
        f"📊 Payout: Dynamic (asked per trade)\n"
        f"🏖️ Holiday: {'ON' if ud.get('holiday') else 'OFF'}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Use /setcapital to change capital",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def show_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"❓ *HELP — LUMINIX GPT TRADES*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 *Paste Signals* — Paste morning signal list\n"
        f"✍️ *Manual Trade* — Enter trade manually\n"
        f"💰 *Balance* — Check current balance\n"
        f"📊 *Daily Report* — Full day summary\n"
        f"🏖️ *Holiday Mode* — Pause/resume bot\n"
        f"🔄 *Reset Session* — Start fresh (same capital)\n"
        f"⚙️ *Settings* — View current settings\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"*Commands:*\n"
        f"/start — Restart bot\n"
        f"/setcapital — Change capital\n"
        f"/report — Daily report\n"
        f"/balance — Quick balance\n"
        f"/reset — Reset session",
        parse_mode="Markdown",
        reply_markup=main_keyboard()
    )

async def cmd_setcapital(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💰 Enter new capital amount in USD:",
        parse_mode="Markdown"
    )
    context.user_data["changing_capital"] = True
    return SET_CAPITAL

async def cmd_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_daily_report(update, context)

async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await show_balance(update, context)

async def cmd_reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reset_session(update, context)

# ─── MAIN ─────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            LOGIN_USER: [MessageHandler(filters.TEXT & ~filters.COMMAND, login_username)],
            LOGIN_PASS: [MessageHandler(filters.TEXT & ~filters.COMMAND, login_password)],
            SET_CAPITAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, set_capital)],
            MAIN_MENU: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message),
                CallbackQueryHandler(handle_callback),
            ],
        },
        fallbacks=[CommandHandler("start", start)],
    )

    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("report", cmd_report))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CommandHandler("reset", cmd_reset))
    app.add_handler(CommandHandler("setcapital", cmd_setcapital))

    print("🚀 LUMINIX GPT TRADES BOT STARTING...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
