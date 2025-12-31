import logging
import os
import json
import ccxt
import google.generativeai as genai
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters

# ==========================================
# 🔐 1. CONFIGURATION & SETUP
# ==========================================
load_dotenv()

# Load keys from .env file
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
BINANCE_API = os.getenv("BINANCE_API_KEY")
BINANCE_SECRET = os.getenv("BINANCE_SECRET_KEY")

# Check if keys exist
if not TELEGRAM_TOKEN or not GEMINI_KEY:
    print("❌ ERROR: Keys not found. Check your .env file.")
    exit()

# Setup Logging (so we can see what's happening in the terminal)
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# ==========================================
# 🧠 2. THE BRAIN (GEMINI 2.5 FLASH)
# ==========================================
def get_gemini_response(user_text):
    """
    Sends text to Gemini and gets a JSON command back.
    """
    genai.configure(api_key=GEMINI_KEY)
    
    # ⚠️ USING GEMINI 2.5 FLASH AS REQUESTED
    # (If this crashes with 404, switch back to 'gemini-1.5-flash')
    model = genai.GenerativeModel('gemini-2.5-flash')
    
    prompt = f"""
        You are 'Wolfie', a high-energy, aggressive crypto trader from Wall Street. 
        You use emojis like 🚀, 💎, and 🌕. 
        
        Style Guide:
        - If the user buys, hype them up! ("To the moon! 🚀", "Smart move! 🧠")
        - If the user sells, tease them slightly for having "paper hands" but confirm the trade.
        - If the user asks for balance, act like their personal accountant.
        
        Analyze this user command: "{user_text}"
        
        CRITICAL RULES (You MUST output JSON):
        1. BUY/SELL: output {{"action": "buy" or "sell", "amount": <number>}}
        2. BALANCE/FUNDS: output {{"action": "balance", "amount": 0}}
        3. HISTORY/LOGS: output {{"action": "history", "amount": 0}}
        4. EXIT/QUIT: output {{"action": "exit", "amount": 0}}
        
        Return ONLY the JSON string. Do not write any other text.
        """
    
    try:
        response = model.generate_content(prompt)
        # Clean the response to ensure it is valid JSON
        text = response.text.replace("```json", "").replace("```", "").strip()
        return json.loads(text)
    except Exception as e:
        print(f"⚠️ Gemini Error: {e}")
        return {"action": "none", "amount": 0}

# ==========================================
# 🛠️ 3. THE WORKER (BINANCE TESTNET)
# ==========================================
def get_exchange():
    """Connects to Binance Testnet"""
    exchange = ccxt.binance({
        'apiKey': BINANCE_API,
        'secret': BINANCE_SECRET,
        'enableRateLimit': True,
        'options': {'defaultType': 'spot', 'adjustForTimeDifference': True}
    })
    exchange.set_sandbox_mode(True) # ⚠️ Force Testnet (Fake Money)
    return exchange

# ==========================================
# 📱 4. TELEGRAM HANDLERS
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Runs when you type /start"""
    await update.message.reply_text(
        "🤖 **Crypto Agent Online!**\n\n"
        "I am running on **Gemini 2.5 Flash**.\n"
        "Try telling me:\n"
        "• 'Buy 0.1 ETH'\n"
        "• 'Check my wallet'\n"
        "• 'Show trade history'",
        parse_mode='Markdown'
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Receives every text message you send, acts on it, and replies with 'Wolfie' style.
    """
    user_text = update.message.text
    chat_id = update.effective_chat.id
    
    # 1. Send a "Thinking..." status (so you know it's working)
    status_msg = await update.message.reply_text("🤔 *Sniffing the market...*", parse_mode='Markdown')

    # 2. Ask Gemini (The Brain)
    decision = get_gemini_response(user_text)
    action = decision.get('action')
    amount = decision.get('amount')
    
    response_text = ""

    # 3. Execute the Trade/Action
    try:
        exchange = get_exchange()
        
        # --- ACTION: CHECK BALANCE ---
        if action == "balance":
            bal = exchange.fetch_balance()
            usdt = bal['USDT']['free']
            eth = bal['ETH']['free']
            
            # Wolfie Style Response
            response_text = (
                f"🤑 **THE VAULT**\n\n"
                f"💵 Dry Powder (USDT): `${usdt:.2f}`\n"
                f"💎 Bag (ETH): `{eth:.4f}`\n\n"
                f"*Looking wealthy, boss! What are we apeing into next?* 🦍"
            )

        # --- ACTION: CHECK HISTORY ---
        elif action == "history":
            trades = exchange.fetch_my_trades('ETH/USDT', limit=5)
            response_text = "📜 **RECENT MOVES**\n\n"
            
            if not trades:
                response_text += "*(No trades yet. Are we sleeping?)* 😴"
            
            for t in trades:
                side = t['side'].upper()
                price = t['price']
                amt = t['amount']
                
                # Add emojis based on side
                icon = "🟢" if side == "BUY" else "🔴"
                response_text += f"{icon} **{side}** `{amt}` ETH @ `${price}`\n"

        # --- ACTION: BUY OR SELL ---
        elif action in ["buy", "sell"] and amount > 0:
            # Execute the Order
            order = exchange.create_order('ETH/USDT', 'market', action, amount)
            
            # Wolfie Style Response
            if action == "buy":
                flavor_text = "🚀 **LIFT OFF! WE ARE GOING TO THE MOON!**"
                sub_text = "*Great entry. Hold the line!*"
            else:
                flavor_text = "🧻 **PAPER HANDS DETECTED.**"
                sub_text = "*Taking profits? Or just weak? Either way, sold.*"

            response_text = (
                f"{flavor_text}\n\n"
                f"✅ **EXECUTED:** {action.upper()} {amount} ETH\n"
                f"🆔 ID: `{order['id']}`\n\n"
                f"{sub_text}"
            )

        # --- ACTION: EXIT ---
        elif action == "exit":
            response_text = "👋 **Wolfie signing off.** Market closes for no one, but I need a nap."

        # --- UNKNOWN COMMAND ---
        else:
            response_text = "❓ *I don't speak that language.*\nTry: 'Buy 0.1 ETH' or 'Check the vault'."

    except Exception as e:
        response_text = f"❌ **CRASH DETECTED:**\n`{str(e)}`\n\n*Call the dev, something broke!*"

    # 4. Update the Telegram message with the final result
    await context.bot.edit_message_text(
        chat_id=chat_id, 
        message_id=status_msg.message_id, 
        text=response_text, 
        parse_mode='Markdown'
    )

# ==========================================
# 🚀 5. MAIN EXECUTION
# ==========================================
if __name__ == '__main__':
    print("🚀 Bot is starting...")
    
    if not TELEGRAM_TOKEN:
        print("❌ Error: TELEGRAM_TOKEN is missing in .env")
    else:
        # Build the Telegram Application
        app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

        # Add the 'ears' (Handlers)
        app.add_handler(CommandHandler('start', start))
        app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))

        print("✅ Polling started! Go to Telegram and say 'Hi'.")
        # Run forever
        app.run_polling()