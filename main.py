# main.py (FULLY FIXED - Join Date Issue)
import logging
import requests
from telegram import Update, ParseMode
from telegram.ext import Updater, CommandHandler, CallbackContext
import re
import json
from datetime import datetime
import sqlite3
import time

# Enable logging
logging.basicConfig(
    format='%(asime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ==========================================================
#           BOT CONFIGURATION
# ==========================================================
BOT_TOKEN = "8220734940:AAFYAa6AIrTw7WL21GwwhbwPOemJaEUYdSg"
ADMIN_IDS = [8077815615, 7459756974]

# ==========================================================
#           CREDITS CONFIGURATION
# ==========================================================
CREDIT_NAME = "@MOD_STAR_OWNER"
DEVELOPER_NAME = "@VIP_X_OFFICIAL"

# ==========================================================
#           API CONFIGURATION
# ==========================================================
# Default API (for Aadhaar, Mail)
apiKeyParts = ["YOUR-PASSWORD"]  # ⚠️ Default API key set karein

# NEW NUMBER API - Separate endpoint for mobile lookups
NUMBER_API_URL = "https://numinfo.asapiservices.workers.dev/mobile-lookup"
NUMBER_API_KEY = "anshapiproplayer"  # Fixed key for number API

endpointMap = {
    "number": "/number/{input}",
    "aadhaar": "/aadhaar/{input}",
    "aadhaar2": "/aadhaar2/{input}",
    "mail": "/email/{input}"
}

API_BASE = "https://database-sigma-nine.vercel.app"

def get_api_url(endpoint, input_value):
    """Get API URL for default endpoints"""
    api_key = ''.join(apiKeyParts)
    return f"{API_BASE}{endpointMap[endpoint].replace('{input}', input_value)}?api_key={api_key}"

def get_number_api_url(mobile_number):
    """Get URL for the dedicated number API"""
    return f"{NUMBER_API_URL}?key={NUMBER_API_KEY}&mobile={mobile_number}"

# ==========================================================
#           DATABASE SETUP
# ==========================================================
def init_database():
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  username TEXT,
                  first_name TEXT,
                  last_name TEXT,
                  is_banned INTEGER DEFAULT 0,
                  is_admin_user INTEGER DEFAULT 0,
                  join_date TEXT,
                  last_usage TEXT,
                  total_queries INTEGER DEFAULT 0)''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS usage_logs
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  command TEXT,
                  input_data TEXT,
                  timestamp TEXT,
                  status TEXT)''')
    
    # Add admins
    for admin_id in ADMIN_IDS:
        c.execute("INSERT OR IGNORE INTO users (user_id, is_admin_user, join_date) VALUES (?, ?, ?)", 
                  (admin_id, 1, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    
    conn.commit()
    conn.close()

# Initialize database
init_database()

def add_user(user_id, username, first_name, last_name):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if not c.fetchone():
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.execute("""INSERT INTO users (user_id, username, first_name, last_name, join_date, last_usage) 
                     VALUES (?, ?, ?, ?, ?, ?)""",
                  (user_id, username, first_name, last_name, current_time, current_time))
    else:
        c.execute("""UPDATE users SET username = ?, first_name = ?, last_name = ?, last_usage = ? 
                     WHERE user_id = ?""",
                  (username, first_name, last_name, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user_id))
    conn.commit()
    conn.close()

def update_user_usage(user_id):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""UPDATE users SET last_usage = ?, total_queries = total_queries + 1 
                 WHERE user_id = ?""", (current_time, user_id))
    conn.commit()
    conn.close()

def log_usage(user_id, command, input_data, status="success"):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""INSERT INTO usage_logs (user_id, command, input_data, timestamp, status) 
                 VALUES (?, ?, ?, ?, ?)""",
              (user_id, command, input_data[:100], current_time, status))
    conn.commit()
    conn.close()

def is_user_banned(user_id):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result and result[0] == 1

def check_is_admin(user_id):
    """Check if user is admin - FIXED: renamed function to avoid conflict"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT is_admin_user FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return (result and result[0] == 1) or (user_id in ADMIN_IDS)

def ban_user(user_id, reason, banned_by):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def unban_user(user_id):
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("UPDATE users SET is_banned = 0 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def get_user_stats():
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
    banned_users = c.fetchone()[0]
    conn.close()
    return {"total_users": total_users, "banned_users": banned_users}

def validate_input(input_text, endpoint):
    if not input_text:
        return False, "Please enter the required information."
    
    if endpoint == "number":
        clean_input = re.sub(r'\D', '', input_text)
        if len(clean_input) < 10:
            return False, "❌ Phone number must be at least 10 digits."
        return True, clean_input
    
    elif endpoint in ["aadhaar", "aadhaar2"]:
        clean_input = re.sub(r'\D', '', input_text)
        if len(clean_input) != 12:
            return False, "❌ Aadhaar number must be exactly 12 digits."
        return True, clean_input
    
    elif endpoint == "mail":
        email_regex = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not re.match(email_regex, input_text):
            return False, "❌ Please enter a valid email address."
        return True, input_text
    
    return False, "❌ Invalid input format."

# ==========================================================
#           COMMAND HANDLERS
# ==========================================================
def start(update: Update, context: CallbackContext):
    user = update.effective_user
    add_user(user.id, user.username, user.first_name, user.last_name)
    
    if is_user_banned(user.id):
        update.message.reply_text("⛔ You are banned from using this bot.")
        return
    
    welcome_message = f"""
╔═══════════════════════╗
    🔍 CYBER INFO BOT 🔍
╚═══════════════════════╝

Welcome {user.first_name}! 👋

━━━━━━━━━━━━━━━━━━━━━━━
📌 CREDITS
━━━━━━━━━━━━━━━━━━━━━━━
● Credit: {CREDIT_NAME}
● Developer: {DEVELOPER_NAME}
━━━━━━━━━━━━━━━━━━━━━━━

📌 AVAILABLE COMMANDS:

/number <10_digit_number> - Get mobile number info
/aadhaar <12_digit_aadhaar> - Get Aadhaar info
/aadhaar2 <12_digit_aadhaar> - Get Aadhaar family info
/mail <email_address> - Get email information
/help - Show this help message
/admin - Admin panel (admins only)

⚡ Examples:
/number 9876543210
/aadhaar 123412341234
    """
    update.message.reply_text(welcome_message)

def help_command(update: Update, context: CallbackContext):
    user = update.effective_user
    
    if is_user_banned(user.id):
        update.message.reply_text("⛔ You are banned from using this bot.")
        return
    
    help_text = f"""
📋 HELP - CYBER INFO BOT

━━━━━━━━━━━━━━━━━━━━━━━
📌 CREDITS
━━━━━━━━━━━━━━━━━━━━━━━
● Credit: {CREDIT_NAME}
● Developer: {DEVELOPER_NAME}
━━━━━━━━━━━━━━━━━━━━━━━

Commands:
🔹 /number [10 digits] - Mobile number lookup
🔹 /aadhaar [12 digits] - Aadhaar number lookup
🔹 /aadhaar2 [12 digits] - Aadhaar family lookup
🔹 /mail [email] - Email information lookup
🔹 /start - Welcome message
🔹 /help - This help message

Format Examples:
/number 9876543210
/aadhaar 123412341234
/mail user@gmail.com
    """
    update.message.reply_text(help_text)

def search_info(update: Update, context: CallbackContext, endpoint: str):
    user = update.effective_user
    
    if is_user_banned(user.id):
        update.message.reply_text("⛔ You are banned from using this bot.")
        return
    
    if not context.args:
        update.message.reply_text(f"❌ Usage: /{endpoint} <input>")
        return
    
    input_text = ' '.join(context.args)
    is_valid, result = validate_input(input_text, endpoint)
    
    if not is_valid:
        update.message.reply_text(result)
        log_usage(user.id, endpoint, input_text, "validation_failed")
        return
    
    valid_input = result
    update_user_usage(user.id)
    
    status_msg = update.message.reply_text(f"🔍 Searching database...\n⏳ Please wait...")
    
    try:
        # Special handling for number endpoint with new API
        if endpoint == "number":
            api_url = get_number_api_url(valid_input)
        else:
            api_url = get_api_url(endpoint, valid_input)
        
        # Make the request
        response = requests.get(api_url, timeout=30)
        
        if response.status_code == 403:
            status_msg.edit_text("❌ Access Denied. Invalid API Key.")
            log_usage(user.id, endpoint, valid_input, "api_key_error")
            return
        elif response.status_code == 404:
            status_msg.edit_text("❌ Service not found.")
            log_usage(user.id, endpoint, valid_input, "not_found")
            return
        elif response.status_code == 500:
            status_msg.edit_text("❌ Server Error. Please try again later or contact admin.")
            log_usage(user.id, endpoint, valid_input, f"server_error_{response.status_code}")
            return
        elif response.status_code != 200:
            status_msg.edit_text(f"❌ API Error: {response.status_code}")
            log_usage(user.id, endpoint, valid_input, f"api_error_{response.status_code}")
            return
        
        response_text = response.text
        
        if not response_text.strip():
            status_msg.edit_text("❌ Empty response from server.")
            log_usage(user.id, endpoint, valid_input, "empty_response")
            return
        
        # Check if response is empty array (like from number API when no data)
        if response_text.strip() == "[]":
            no_data_message = f"""
========================================
📌 CREDITS
========================================
● Credit: {CREDIT_NAME}
● Developer: {DEVELOPER_NAME}

========================================
🔍 SEARCH RESULTS
========================================
● Status: no_data
● Type: {endpoint.upper()}
● Input: {valid_input}
● Message: No information found for this {endpoint}
"""
            status_msg.edit_text(no_data_message)
            log_usage(user.id, endpoint, valid_input, "no_data")
            return
        
        try:
            data = response.json()
            
            # Format with new credits
            formatted_result = f"""
========================================
📌 CREDITS
========================================
● Credit: {CREDIT_NAME}
● Developer: {DEVELOPER_NAME}

========================================
🔍 SEARCH RESULTS
========================================
● Status: success
● Type: {endpoint.upper()}
● Input: {valid_input}
● Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
● Results: {json.dumps(data, indent=2, ensure_ascii=False)}
"""
            
            if len(formatted_result) > 4000:
                chunks = [formatted_result[i:i+4000] for i in range(0, len(formatted_result), 4000)]
                
                status_msg.delete()
                
                update.message.reply_text(
                    f"✅ SEARCH COMPLETE - Part 1/{len(chunks)}"
                )
                
                for i, chunk in enumerate(chunks, 1):
                    update.message.reply_text(f"```\n{chunk}\n```")
                    time.sleep(0.5)
            else:
                status_msg.edit_text(formatted_result)
            
            log_usage(user.id, endpoint, valid_input, "success")
        
        except json.JSONDecodeError:
            # If not JSON, show as plain text with credits
            plain_result = f"""
========================================
📌 CREDITS
========================================
● Credit: {CREDIT_NAME}
● Developer: {DEVELOPER_NAME}

========================================
🔍 SEARCH RESULTS
========================================
● Status: success
● Type: {endpoint.upper()}
● Input: {valid_input}
● Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
● Results: {response_text}
"""
            if len(plain_result) > 4000:
                status_msg.edit_text("⚠️ Response too long, showing preview:")
                update.message.reply_text(plain_result[:4000] + "...")
            else:
                status_msg.edit_text(plain_result)
            log_usage(user.id, endpoint, valid_input, "success_non_json")
    
    except requests.exceptions.RequestException as e:
        status_msg.edit_text(f"❌ Network Error: {str(e)}")
        log_usage(user.id, endpoint, valid_input, f"network_error")
    except Exception as e:
        status_msg.edit_text(f"❌ Unexpected Error: {str(e)}")
        log_usage(user.id, endpoint, valid_input, f"unexpected_error")

def number_command(update: Update, context: CallbackContext):
    search_info(update, context, "number")

def aadhaar_command(update: Update, context: CallbackContext):
    search_info(update, context, "aadhaar")

def aadhaar2_command(update: Update, context: CallbackContext):
    search_info(update, context, "aadhaar2")

def mail_command(update: Update, context: CallbackContext):
    search_info(update, context, "mail")

# ==========================================================
#           ADMIN COMMANDS (FIXED - Join Date Issue)
# ==========================================================
def admin_panel(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    admin_text = f"""
👑 ADMIN PANEL 👑

━━━━━━━━━━━━━━━━━━━━━━━
📌 CREDITS
━━━━━━━━━━━━━━━━━━━━━━━
● Credit: {CREDIT_NAME}
● Developer: {DEVELOPER_NAME}
━━━━━━━━━━━━━━━━━━━━━━━

Available Commands:

📊 /stats - View bot statistics
👥 /users - List all users
🚫 /banned - List banned users
🔨 /ban [user_id] [reason] - Ban a user
✅ /unban [user_id] - Unban a user
🔍 /search [user_id] - Search user details

Examples:
/ban 123456789 Spamming
/users
    """
    update.message.reply_text(admin_text)

def stats_command(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    stats = get_user_stats()
    
    stats_text = f"""
📊 BOT STATISTICS
━━━━━━━━━━━━━━━━━━━

👥 Total Users: {stats['total_users']}
🚫 Banned Users: {stats['banned_users']}
    """
    update.message.reply_text(stats_text)

def users_command(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("""SELECT user_id, username, first_name, is_banned, is_admin_user, join_date, total_queries 
                 FROM users ORDER BY join_date DESC LIMIT 20""")
    users = c.fetchall()
    conn.close()
    
    if not users:
        update.message.reply_text("No users found.")
        return
    
    user_list = "👥 USER LIST\n━━━━━━━━━━━━━━━━━━━\n\n"
    
    for user in users:
        user_id, username, first_name, is_banned, is_admin_user, join_date, total_queries = user
        status = "🚫 BANNED" if is_banned else "✅ ACTIVE"
        admin_star = "👑 " if is_admin_user else ""
        username_display = f"@{username}" if username else "No username"
        
        # FIXED: Handle None values for join_date
        join_date_str = join_date[:10] if join_date else "N/A"
        
        user_list += f"{admin_star}ID: {user_id}\n"
        user_list += f"Name: {first_name}\n"
        user_list += f"Username: {username_display}\n"
        user_list += f"Status: {status}\n"
        user_list += f"Queries: {total_queries}\n"
        user_list += f"Joined: {join_date_str}\n"
        user_list += f"━━━━━━━━━━━━━━\n"
    
    if len(user_list) > 4000:
        for i in range(0, len(user_list), 4000):
            update.message.reply_text(user_list[i:i+4000])
    else:
        update.message.reply_text(user_list)

def banned_command(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT user_id, username FROM users WHERE is_banned = 1")
    banned = c.fetchall()
    conn.close()
    
    if not banned:
        update.message.reply_text("No banned users found.")
        return
    
    banned_text = "🚫 BANNED USERS\n━━━━━━━━━━━━━━━━━━━\n\n"
    
    for user_id, username in banned:
        username_display = f"@{username}" if username else "No username"
        banned_text += f"• {user_id} - {username_display}\n"
    
    update.message.reply_text(banned_text)

def ban_command(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    if len(context.args) < 1:
        update.message.reply_text("❌ Usage: /ban <user_id> [reason]")
        return
    
    try:
        user_id = int(context.args[0])
        reason = ' '.join(context.args[1:]) if len(context.args) > 1 else "No reason provided"
        
        if user_id in ADMIN_IDS:
            update.message.reply_text("❌ Cannot ban an admin!")
            return
        
        ban_user(user_id, reason, update.effective_user.id)
        update.message.reply_text(f"✅ User {user_id} has been banned.\nReason: {reason}")
    
    except ValueError:
        update.message.reply_text("❌ Invalid user ID format.")

def unban_command(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    if len(context.args) < 1:
        update.message.reply_text("❌ Usage: /unban <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        unban_user(user_id)
        update.message.reply_text(f"✅ User {user_id} has been unbanned.")
    
    except ValueError:
        update.message.reply_text("❌ Invalid user ID format.")

def search_user_command(update: Update, context: CallbackContext):
    if not check_is_admin(update.effective_user.id):
        update.message.reply_text("⛔ Access Denied!")
        return
    
    if len(context.args) < 1:
        update.message.reply_text("❌ Usage: /search <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        
        conn = sqlite3.connect('bot_database.db')
        c = conn.cursor()
        c.execute("""SELECT user_id, username, first_name, last_name, is_banned, is_admin_user, 
                            join_date, last_usage, total_queries 
                     FROM users WHERE user_id = ?""", (user_id,))
        user = c.fetchone()
        
        if not user:
            update.message.reply_text(f"❌ User {user_id} not found.")
            conn.close()
            return
        
        c.execute("""SELECT command, input_data, timestamp, status 
                     FROM usage_logs WHERE user_id = ? 
                     ORDER BY timestamp DESC LIMIT 5""", (user_id,))
        recent_usage = c.fetchall()
        conn.close()
        
        user_id, username, first_name, last_name, is_banned, is_admin_user, join_date, last_usage, total_queries = user
        
        # FIXED: Handle None values
        join_date_str = join_date if join_date else "N/A"
        last_usage_str = last_usage if last_usage else "N/A"
        username_str = f"@{username}" if username else "None"
        
        user_text = f"""
🔍 USER DETAILS
━━━━━━━━━━━━━━━━━━━

ID: {user_id}
Name: {first_name} {last_name or ''}
Username: {username_str}
Status: {'🚫 BANNED' if is_banned else '✅ ACTIVE'}
Admin: {'👑 Yes' if is_admin_user else '❌ No'}
Total Queries: {total_queries}
Joined: {join_date_str}
Last Active: {last_usage_str}

Recent Activity:
"""
        
        for cmd, inp, ts, status in recent_usage:
            emoji = "✅" if status == "success" else "❌"
            user_text += f"{emoji} /{cmd} - {inp[:30]}... ({ts[:16]})\n"
        
        update.message.reply_text(user_text)
    
    except ValueError:
        update.message.reply_text("❌ Invalid user ID format.")

# ==========================================================
#           MAIN FUNCTION
# ==========================================================
def main():
    """Start the bot"""
    
    # Create Updater
    updater = Updater(BOT_TOKEN, use_context=True)
    
    # Get dispatcher
    dp = updater.dispatcher
    
    # Register command handlers
    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CommandHandler("help", help_command))
    dp.add_handler(CommandHandler("number", number_command))
    dp.add_handler(CommandHandler("aadhaar", aadhaar_command))
    dp.add_handler(CommandHandler("aadhaar2", aadhaar2_command))
    dp.add_handler(CommandHandler("mail", mail_command))
    
    # Admin commands
    dp.add_handler(CommandHandler("admin", admin_panel))
    dp.add_handler(CommandHandler("stats", stats_command))
    dp.add_handler(CommandHandler("users", users_command))
    dp.add_handler(CommandHandler("banned", banned_command))
    dp.add_handler(CommandHandler("ban", ban_command))
    dp.add_handler(CommandHandler("unban", unban_command))
    dp.add_handler(CommandHandler("search", search_user_command))
    
    # Start the Bot
    print("✅ Bot is starting...")
    print(f"👑 Admin IDs: {ADMIN_IDS}")
    print(f"📱 Credit: {CREDIT_NAME}")
    print(f"👨‍💻 Developer: {DEVELOPER_NAME}")
    print("📱 Number API: https://numinfo.asapiservices.workers.dev")
    print("Press Ctrl+C to stop")
    
    updater.start_polling()
    updater.idle()

if __name__ == '__main__':
    main()
