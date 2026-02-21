import logging
import aiohttp
from telegram import Update, ParseMode
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, CallbackContext
import re
import json
from datetime import datetime, timedelta
import os
import sqlite3
from functools import wraps

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger(__name__)

# ==========================================================
#           BOT CONFIGURATION
# ==========================================================
BOT_TOKEN = "8220734940:AAFYAa6AIrTw7WL21GwwhbwPOemJaEUYdSg"
ADMIN_IDS = [8077815615, 7459756974]  # Admin IDs

# ==========================================================
#           SECURE API CONFIGURATION
# ==========================================================
apiKeyParts = [
    "YOUR-", 
    "PASS",   
    "WORD"    
]

endpointMap = {
    "number": "/number/{input}",
    "aadhaar": "/aadhaar/{input}",
    "aadhaar2": "/aadhaar2/{input}",
    "mail": "/email/{input}"
}

API_BASE = "https://database-sigma-nine.vercel.app"

def get_api_url(endpoint, input_value):
    api_key = ''.join(apiKeyParts)
    return f"{API_BASE}{endpointMap[endpoint].replace('{input}', input_value)}?api_key={api_key}"

# ==========================================================
#           DATABASE SETUP
# ==========================================================
def init_database():
    """Initialize SQLite database"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    
    # Create users table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  username TEXT,
                  first_name TEXT,
                  last_name TEXT,
                  is_banned INTEGER DEFAULT 0,
                  is_admin INTEGER DEFAULT 0,
                  join_date TEXT,
                  last_usage TEXT,
                  total_queries INTEGER DEFAULT 0)''')
    
    # Create usage_logs table
    c.execute('''CREATE TABLE IF NOT EXISTS usage_logs
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  command TEXT,
                  input_data TEXT,
                  timestamp TEXT,
                  status TEXT)''')
    
    # Create banned_users table
    c.execute('''CREATE TABLE IF NOT EXISTS banned_users
                 (user_id INTEGER PRIMARY KEY,
                  username TEXT,
                  ban_reason TEXT,
                  banned_by INTEGER,
                  ban_date TEXT)''')
    
    # Insert admins
    for admin_id in ADMIN_IDS:
        c.execute("INSERT OR IGNORE INTO users (user_id, is_admin) VALUES (?, ?)", 
                  (admin_id, 1))
    
    conn.commit()
    conn.close()

# Initialize database
init_database()

# ==========================================================
#           DATABASE FUNCTIONS
# ==========================================================
def add_user(user_id, username, first_name, last_name):
    """Add new user to database"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if not c.fetchone():
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.execute("""INSERT INTO users 
                     (user_id, username, first_name, last_name, join_date, last_usage, total_queries) 
                     VALUES (?, ?, ?, ?, ?, ?, ?)""",
                  (user_id, username, first_name, last_name, current_time, current_time, 0))
    else:
        # Update username if changed
        c.execute("""UPDATE users SET username = ?, first_name = ?, last_name = ? 
                     WHERE user_id = ?""", (username, first_name, last_name, user_id))
    
    conn.commit()
    conn.close()

def update_user_usage(user_id):
    """Update user's last usage and increment query count"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""UPDATE users SET last_usage = ?, total_queries = total_queries + 1 
                 WHERE user_id = ?""", (current_time, user_id))
    conn.commit()
    conn.close()

def log_usage(user_id, command, input_data, status="success"):
    """Log user command usage"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""INSERT INTO usage_logs (user_id, command, input_data, timestamp, status) 
                 VALUES (?, ?, ?, ?, ?)""",
              (user_id, command, input_data[:100], current_time, status))  # Limit input data length
    conn.commit()
    conn.close()

def is_user_banned(user_id):
    """Check if user is banned"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return result and result[0] == 1

def ban_user(user_id, reason, banned_by):
    """Ban a user"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    
    # Get username
    c.execute("SELECT username FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    username = result[0] if result else "Unknown"
    
    # Update users table
    c.execute("UPDATE users SET is_banned = 1 WHERE user_id = ?", (user_id,))
    
    # Add to banned_users table
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""INSERT OR REPLACE INTO banned_users 
                 (user_id, username, ban_reason, banned_by, ban_date) 
                 VALUES (?, ?, ?, ?, ?)""",
              (user_id, username, reason, banned_by, current_time))
    
    conn.commit()
    conn.close()

def unban_user(user_id):
    """Unban a user"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("UPDATE users SET is_banned = 0 WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM banned_users WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def is_admin(user_id):
    """Check if user is admin"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT is_admin FROM users WHERE user_id = ?", (user_id,))
    result = c.fetchone()
    conn.close()
    return (result and result[0] == 1) or (user_id in ADMIN_IDS)

def get_user_stats():
    """Get user statistics"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    
    # Total users
    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0]
    
    # Banned users
    c.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
    banned_users = c.fetchone()[0]
    
    # Active today
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("SELECT COUNT(DISTINCT user_id) FROM usage_logs WHERE timestamp LIKE ?", (f"{today}%",))
    active_today = c.fetchone()[0]
    
    # Total queries
    c.execute("SELECT COUNT(*) FROM usage_logs")
    total_queries = c.fetchone()[0]
    
    conn.close()
    
    return {
        "total_users": total_users,
        "banned_users": banned_users,
        "active_today": active_today,
        "total_queries": total_queries
    }

def get_all_users(limit=50, offset=0):
    """Get list of all users"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("""SELECT user_id, username, first_name, last_name, is_banned, is_admin, 
                        join_date, last_usage, total_queries 
                 FROM users ORDER BY join_date DESC LIMIT ? OFFSET ?""", (limit, offset))
    users = c.fetchall()
    conn.close()
    return users

def get_banned_users():
    """Get list of banned users"""
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("""SELECT user_id, username, ban_reason, ban_date FROM banned_users 
                 ORDER BY ban_date DESC""")
    banned = c.fetchall()
    conn.close()
    return banned

# ==========================================================
#           ADMIN DECORATOR
# ==========================================================
def admin_only(func):
    """Decorator to restrict commands to admins only"""
    @wraps(func)
    def wrapper(update: Update, context: CallbackContext, *args, **kwargs):
        user_id = update.effective_user.id
        if not is_admin(user_id):
            update.message.reply_text("⛔ Access Denied! This command is for admins only.")
            return
        return func(update, context, *args, **kwargs)
    return wrapper

# ==========================================================
#           VALIDATION FUNCTIONS
# ==========================================================
def validate_input(input_text, endpoint):
    """Validate input based on endpoint type"""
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
    """Send a welcome message when /start is issued."""
    user = update.effective_user
    
    # Add user to database
    add_user(user.id, user.username, user.first_name, user.last_name)
    
    # Check if banned
    if is_user_banned(user.id):
        update.message.reply_text("⛔ You are banned from using this bot.")
        return
    
    welcome_message = f"""
╔═══════════════════════╗
    🔍 CYBER INFO BOT 🔍
╚═══════════════════════╝

Welcome {user.first_name}! 👋

This bot provides information lookup services using secure API.

📌 *AVAILABLE COMMANDS:*

/number <10_digit_number> - Get mobile number info
/aadhaar <12_digit_aadhaar> - Get Aadhaar info
/aadhaar2 <12_digit_aadhaar> - Get Aadhaar family info
/mail <email_address> - Get email information
/help - Show this help message

⚡ *Examples:*
/number 9876543210
/aadhaar 123412341234
/mail example@gmail.com

━━━━━━━━━━━━━━━━━━━━━━━
⚠️ *Note:* Use responsibly. This service is for educational purposes only.
    """
    update.message.reply_text(welcome_message, parse_mode=ParseMode.MARKDOWN)

def help_command(update: Update, context: CallbackContext):
    """Send help message."""
    user = update.effective_user
    
    if is_user_banned(user.id):
        update.message.reply_text("⛔ You are banned from using this bot.")
        return
    
    help_text = """
📋 *HELP - CYBER INFO BOT*

*Commands:*
🔹 /number [10 digits] - Mobile number lookup
🔹 /aadhaar [12 digits] - Aadhaar number lookup
🔹 /aadhaar2 [12 digits] - Aadhaar family lookup
🔹 /mail [email] - Email information lookup
🔹 /start - Welcome message
🔹 /help - This help message

*Format Examples:*
/number 9876543210
/aadhaar 123412341234
/aadhaar2 123412341234
/mail user@gmail.com

*Note:* All inputs are validated before processing.
    """
    update.message.reply_text(help_text, parse_mode=ParseMode.MARKDOWN)

async def search_info(update: Update, context: CallbackContext, endpoint: str):
    """Generic function to search information"""
    user = update.effective_user
    
    # Check if banned
    if is_user_banned(user.id):
        update.message.reply_text("⛔ You are banned from using this bot.")
        return
    
    # Check if argument provided
    if not context.args:
        update.message.reply_text(f"❌ Usage: /{endpoint} <input>")
        return
    
    # Get input and validate
    input_text = ' '.join(context.args)
    is_valid, result = validate_input(input_text, endpoint)
    
    if not is_valid:
        update.message.reply_text(result)
        log_usage(user.id, endpoint, input_text, "validation_failed")
        return
    
    valid_input = result
    
    # Update user usage
    update_user_usage(user.id)
    
    # Show searching status
    status_msg = update.message.reply_text(f"🔍 Searching database...\n⏳ Please wait...")
    
    try:
        # Get API URL
        api_url = get_api_url(endpoint, valid_input)
        
        # Make async request
        async with aiohttp.ClientSession() as session:
            async with session.get(api_url) as response:
                
                if response.status == 403:
                    await status_msg.edit_text("❌ Access Denied. Invalid API Key.")
                    log_usage(user.id, endpoint, valid_input, "api_key_error")
                    return
                elif response.status == 404:
                    await status_msg.edit_text("❌ Service not found.")
                    log_usage(user.id, endpoint, valid_input, "not_found")
                    return
                elif response.status != 200:
                    await status_msg.edit_text(f"❌ API Error: {response.status}")
                    log_usage(user.id, endpoint, valid_input, f"api_error_{response.status}")
                    return
                
                # Get response text
                response_text = await response.text()
                
                if not response_text.strip():
                    await status_msg.edit_text("❌ Empty response from server.")
                    log_usage(user.id, endpoint, valid_input, "empty_response")
                    return
                
                # Try to parse and format JSON
                try:
                    data = json.loads(response_text)
                    
                    # Format JSON nicely
                    formatted_json = json.dumps(data, indent=2, ensure_ascii=False)
                    
                    # Check message length
                    if len(formatted_json) > 4000:
                        # Split into multiple messages
                        chunks = [formatted_json[i:i+4000] for i in range(0, len(formatted_json), 4000)]
                        
                        await status_msg.delete()
                        
                        # Send header
                        await update.message.reply_text(
                            f"✅ *SEARCH COMPLETE*\n━━━━━━━━━━━━━━━━━━━\n*Type:* {endpoint.upper()}\n*Input:* `{valid_input}`\n━━━━━━━━━━━━━━━━━━━\n*Results:* (Part 1/{len(chunks)})",
                            parse_mode=ParseMode.MARKDOWN
                        )
                        
                        # Send chunks
                        for i, chunk in enumerate(chunks, 1):
                            await update.message.reply_text(f"```json\n{chunk}\n```", parse_mode=ParseMode.MARKDOWN)
                    else:
                        # Send single message
                        await status_msg.edit_text(
                            f"✅ *SEARCH COMPLETE*\n━━━━━━━━━━━━━━━━━━━\n*Type:* {endpoint.upper()}\n*Input:* `{valid_input}`\n━━━━━━━━━━━━━━━━━━━\n*Results:*\n```json\n{formatted_json}\n```",
                            parse_mode=ParseMode.MARKDOWN
                        )
                    
                    log_usage(user.id, endpoint, valid_input, "success")
                
                except json.JSONDecodeError:
                    # If not JSON, show as plain text
                    if len(response_text) > 4000:
                        await status_msg.edit_text("⚠️ Response too long, showing preview:")
                        await update.message.reply_text(response_text[:4000] + "...")
                    else:
                        await status_msg.edit_text(
                            f"✅ *SEARCH COMPLETE*\n━━━━━━━━━━━━━━━━━━━\n*Type:* {endpoint.upper()}\n*Input:* `{valid_input}`\n━━━━━━━━━━━━━━━━━━━\n*Results:*\n{response_text}",
                            parse_mode=ParseMode.MARKDOWN
                        )
                    log_usage(user.id, endpoint, valid_input, "success_non_json")
    
    except aiohttp.ClientError as e:
        await status_msg.edit_text(f"❌ Network Error: {str(e)}")
        log_usage(user.id, endpoint, valid_input, f"network_error")
    except Exception as e:
        await status_msg.edit_text(f"❌ Unexpected Error: {str(e)}")
        log_usage(user.id, endpoint, valid_input, f"unexpected_error")

# Command handlers
def number_command(update: Update, context: CallbackContext):
    asyncio.run_coroutine_threadsafe(
        search_info(update, context, "number"),
        context.bot.loop
    )

def aadhaar_command(update: Update, context: CallbackContext):
    asyncio.run_coroutine_threadsafe(
        search_info(update, context, "aadhaar"),
        context.bot.loop
    )

def aadhaar2_command(update: Update, context: CallbackContext):
    asyncio.run_coroutine_threadsafe(
        search_info(update, context, "aadhaar2"),
        context.bot.loop
    )

def mail_command(update: Update, context: CallbackContext):
    asyncio.run_coroutine_threadsafe(
        search_info(update, context, "mail"),
        context.bot.loop
    )

# ==========================================================
#           ADMIN COMMANDS
# ==========================================================
@admin_only
def admin_panel(update: Update, context: CallbackContext):
    """Show admin panel"""
    admin_text = """
👑 *ADMIN PANEL* 👑

*Available Commands:*

📊 `/stats` - View bot statistics
👥 `/users [page]` - List all users (10 per page)
🚫 `/banned` - List banned users
🔨 `/ban user_id [reason]` - Ban a user
✅ `/unban user_id` - Unban a user
🔍 `/search user_id` - Search user details
📈 `/usage [user_id]` - View usage logs
📋 `/commands` - Show all admin commands

*Examples:*
/ban 123456789 Spamming
/users 2
/search 123456789
    """
    update.message.reply_text(admin_text, parse_mode=ParseMode.MARKDOWN)

@admin_only
def stats_command(update: Update, context: CallbackContext):
    """Show bot statistics"""
    stats = get_user_stats()
    
    stats_text = f"""
📊 *BOT STATISTICS*
━━━━━━━━━━━━━━━━━━━

👥 *Total Users:* `{stats['total_users']}`
🚫 *Banned Users:* `{stats['banned_users']}`
📱 *Active Today:* `{stats['active_today']}`
🔍 *Total Queries:* `{stats['total_queries']}`

━━━━━━━━━━━━━━━━━━━
    """
    update.message.reply_text(stats_text, parse_mode=ParseMode.MARKDOWN)

@admin_only
def users_command(update: Update, context: CallbackContext):
    """List all users"""
    page = 1
    if context.args and context.args[0].isdigit():
        page = int(context.args[0])
    
    users_per_page = 10
    offset = (page - 1) * users_per_page
    
    users = get_all_users(users_per_page, offset)
    
    if not users:
        update.message.reply_text("No users found.")
        return
    
    total_users = get_user_stats()['total_users']
    total_pages = (total_users + users_per_page - 1) // users_per_page
    
    user_list = f"👥 *USER LIST (Page {page}/{total_pages})*\n━━━━━━━━━━━━━━━━━━━\n\n"
    
    for user in users:
        user_id, username, first_name, last_name, is_banned, is_admin, join_date, last_usage, total_queries = user
        status = "🚫 BANNED" if is_banned else "✅ ACTIVE"
        admin_star = "👑 " if is_admin else ""
        username_display = f"@{username}" if username else "No username"
        
        user_list += f"{admin_star}*ID:* `{user_id}`\n"
        user_list += f"*Name:* {first_name} {last_name or ''}\n"
        user_list += f"*Username:* {username_display}\n"
        user_list += f"*Status:* {status}\n"
        user_list += f"*Queries:* {total_queries}\n"
        user_list += f"*Joined:* {join_date[:10]}\n"
        user_list += f"━━━━━━━━━━━━━━\n"
    
    user_list += f"\nPage {page}/{total_pages}\n"
    user_list += f"Use /users {page+1} for next page"
    
    update.message.reply_text(user_list, parse_mode=ParseMode.MARKDOWN)

@admin_only
def banned_command(update: Update, context: CallbackContext):
    """List banned users"""
    banned = get_banned_users()
    
    if not banned:
        update.message.reply_text("No banned users found.")
        return
    
    banned_text = "🚫 *BANNED USERS*\n━━━━━━━━━━━━━━━━━━━\n\n"
    
    for user in banned:
        user_id, username, reason, ban_date = user
        username_display = f"@{username}" if username else "No username"
        
        banned_text += f"*ID:* `{user_id}`\n"
        banned_text += f"*Username:* {username_display}\n"
        banned_text += f"*Reason:* {reason or 'Not specified'}\n"
        banned_text += f"*Banned on:* {ban_date[:10]}\n"
        banned_text += f"━━━━━━━━━━━━━━\n"
    
    update.message.reply_text(banned_text, parse_mode=ParseMode.MARKDOWN)

@admin_only
def ban_command(update: Update, context: CallbackContext):
    """Ban a user"""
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
        update.message.reply_text(f"✅ User `{user_id}` has been banned.\nReason: {reason}", parse_mode=ParseMode.MARKDOWN)
    
    except ValueError:
        update.message.reply_text("❌ Invalid user ID format.")

@admin_only
def unban_command(update: Update, context: CallbackContext):
    """Unban a user"""
    if len(context.args) < 1:
        update.message.reply_text("❌ Usage: /unban <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        unban_user(user_id)
        update.message.reply_text(f"✅ User `{user_id}` has been unbanned.", parse_mode=ParseMode.MARKDOWN)
    
    except ValueError:
        update.message.reply_text("❌ Invalid user ID format.")

@admin_only
def search_user_command(update: Update, context: CallbackContext):
    """Search user details"""
    if len(context.args) < 1:
        update.message.reply_text("❌ Usage: /search <user_id>")
        return
    
    try:
        user_id = int(context.args[0])
        
        conn = sqlite3.connect('bot_database.db')
        c = conn.cursor()
        
        # Get user details
        c.execute("""SELECT user_id, username, first_name, last_name, is_banned, is_admin, 
                            join_date, last_usage, total_queries 
                     FROM users WHERE user_id = ?""", (user_id,))
        user = c.fetchone()
        
        if not user:
            update.message.reply_text(f"❌ User `{user_id}` not found in database.", parse_mode=ParseMode.MARKDOWN)
            conn.close()
            return
        
        # Get recent usage
        c.execute("""SELECT command, input_data, timestamp, status 
                     FROM usage_logs WHERE user_id = ? 
                     ORDER BY timestamp DESC LIMIT 5""", (user_id,))
        recent_usage = c.fetchall()
        
        conn.close()
        
        user_id, username, first_name, last_name, is_banned, is_admin, join_date, last_usage, total_queries = user
        
        user_text = f"""
🔍 *USER DETAILS*
━━━━━━━━━━━━━━━━━━━

*ID:* `{user_id}`
*Name:* {first_name} {last_name or ''}
*Username:* @{username if username else 'None'}
*Status:* {'🚫 BANNED' if is_banned else '✅ ACTIVE'}
*Admin:* {'👑 Yes' if is_admin else '❌ No'}
*Total Queries:* {total_queries}
*Joined:* {join_date}
*Last Active:* {last_usage}

*Recent Activity:*
"""
        
        for cmd, inp, ts, status in recent_usage:
            emoji = "✅" if status == "success" else "❌"
            user_text += f"{emoji} /{cmd} - {inp[:30]}... ({ts[:16]})\n"
        
        update.message.reply_text(user_text, parse_mode=ParseMode.MARKDOWN)
    
    except ValueError:
        update.message.reply_text("❌ Invalid user ID format.")

@admin_only
def usage_command(update: Update, context: CallbackContext):
    """View usage logs"""
    if len(context.args) >= 1:
        # View specific user usage
        try:
            user_id = int(context.args[0])
            
            conn = sqlite3.connect('bot_database.db')
            c = conn.cursor()
            c.execute("""SELECT command, input_data, timestamp, status 
                         FROM usage_logs WHERE user_id = ? 
                         ORDER BY timestamp DESC LIMIT 20""", (user_id,))
            logs = c.fetchall()
            conn.close()
            
            if not logs:
                update.message.reply_text(f"No usage logs found for user `{user_id}`.", parse_mode=ParseMode.MARKDOWN)
                return
            
            log_text = f"📊 *USAGE LOGS - User {user_id}*\n━━━━━━━━━━━━━━━━━━━\n\n"
            
            for cmd, inp, ts, status in logs:
                emoji = "✅" if status == "success" else "❌"
                log_text += f"{emoji} /{cmd}\n"
                log_text += f"   Input: `{inp}`\n"
                log_text += f"   Time: {ts}\n"
                log_text += f"   Status: {status}\n"
                log_text += f"━━━━━━━━\n"
            
            update.message.reply_text(log_text[:4000], parse_mode=ParseMode.MARKDOWN)
            
        except ValueError:
            update.message.reply_text("❌ Invalid user ID format.")
    
    else:
        # View overall usage stats
        conn = sqlite3.connect('bot_database.db')
        c = conn.cursor()
        
        # Commands usage count
        c.execute("""SELECT command, COUNT(*) as count 
                     FROM usage_logs 
                     GROUP BY command 
                     ORDER BY count DESC""")
        cmd_stats = c.fetchall()
        
        # Today's usage
        today = datetime.now().strftime("%Y-%m-%d")
        c.execute("SELECT COUNT(*) FROM usage_logs WHERE timestamp LIKE ?", (f"{today}%",))
        today_count = c.fetchone()[0]
        
        conn.close()
        
        usage_text = f"""
📈 *USAGE STATISTICS*
━━━━━━━━━━━━━━━━━━━

📊 *Today's Queries:* {today_count}

*Command Breakdown:*
"""
        
        for cmd, count in cmd_stats:
            usage_text += f"🔹 /{cmd}: {count} times\n"
        
        update.message.reply_text(usage_text, parse_mode=ParseMode.MARKDOWN)

@admin_only
def broadcast_command(update: Update, context: CallbackContext):
    """Broadcast message to all users"""
    if len(context.args) < 1:
        update.message.reply_text("❌ Usage: /broadcast <message>")
        return
    
    message = ' '.join(context.args)
    
    conn = sqlite3.connect('bot_database.db')
    c = conn.cursor()
    c.execute("SELECT user_id FROM users WHERE is_banned = 0")
    users = c.fetchall()
    conn.close()
    
    sent = 0
    failed = 0
    
    status_msg = update.message.reply_text(f"📢 Broadcasting to {len(users)} users...")
    
    for (user_id,) in users:
        try:
            context.bot.send_message(
                chat_id=user_id,
                text=f"📢 *BROADCAST MESSAGE*\n\n{message}",
                parse_mode=ParseMode.MARKDOWN
            )
            sent += 1
        except:
            failed += 1
        
        # Small delay to avoid flooding
        if sent % 10 == 0:
            asyncio.run_coroutine_threadsafe(
                status_msg.edit_text(f"📢 Broadcast progress: {sent} sent, {failed} failed..."),
                context.bot.loop
            )
    
    status_msg.edit_text(f"✅ Broadcast complete!\nSent: {sent}\nFailed: {failed}")

def error_handler(update: Update, context: CallbackContext):
    """Log errors"""
    logger.warning(f"Update {update} caused error {context.error}")
    
    try:
        if update and update.effective_message:
            update.effective_message.reply_text("❌ An error occurred. Please try again later.")
    except:
        pass

# ==========================================================
#           MAIN FUNCTION
# ==========================================================
def main():
    """Start the bot"""
    
    # Create the Updater
    updater = Updater(BOT_TOKEN, use_context=True)
    
    # Get the dispatcher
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
    dp.add_handler(CommandHandler("usage", usage_command))
    dp.add_handler(CommandHandler("broadcast", broadcast_command))
    
    # Log all errors
    dp.add_error_handler(error_handler)
    
    # Start the Bot
    updater.start_polling()
    
    print(f"✅ Bot is running...")
    print(f"👑 Admin IDs: {ADMIN_IDS}")
    print("Press Ctrl+C to stop")
    
    # Run the bot
    updater.idle()

if __name__ == '__main__':
    import asyncio
    main()