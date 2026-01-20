import telebot
import requests
import psycopg2
import threading
import time
import os
from flask import Flask
from telebot import types

# --- Configuration ---
TOKEN = '8514502979:AAH2u7kUfWa6ggEEp35EV1H8rIOKW7QaeQo'
# Render ရဲ့ Dashboard က Environment Variables ထဲမှာ DATABASE_URL ကို ထည့်ပေးရပါမယ်
DATABASE_URL = os.environ.get('DATABASE_URL') 
bot = telebot.TeleBot(TOKEN)
server = Flask(__name__)

# --- Render Health Check (Render ပေါ်မှာ Bot မသေအောင်ထားခြင်း) ---
@server.route('/')
def webhook():
    return "Bot is running!", 200

# --- Database Connection (PostgreSQL) ---
def get_db_connection():
    return psycopg2.connect(DATABASE_URL, sslmode='require')

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users 
        (user_id BIGINT PRIMARY KEY, phone TEXT, token TEXT, bet_sequence TEXT, 
         status INTEGER DEFAULT 0, current_step INTEGER DEFAULT 0)''')
    conn.commit()
    cursor.close()
    conn.close()

# --- Main Menu Keyboard ---
def main_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton(" Login", callback_data='login'),
        types.InlineKeyboardButton(" Bet Size သတ်မှတ်", callback_data='set_amount'),
        types.InlineKeyboardButton(" Auto Start", callback_data='start_bot'),
        types.InlineKeyboardButton(" Stop", callback_data='stop_bot')
    )
    return markup

# --- Handlers ---
@bot.message_handler(commands=['start'])
def start(message):
    bot.send_message(message.chat.id, " 777 Auto Bet (Cloud Version)\n\nBet Size ကို '100 300 900' ပုံစံမျိုး စာဖြင့် ရိုက်ထည့်နိုင်ပါသည်။", reply_markup=main_menu())

@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    conn = get_db_connection()
    cursor = conn.cursor()
    user_id = call.from_user.id

    if call.data == 'login':
        msg = bot.send_message(call.message.chat.id, "ဖုန်းနံပါတ်နှင့် Password ကို (Phone:Password) ပုံစံဖြင့် ပို့ပေးပါ-")
        bot.register_next_step_handler(msg, process_login)
    elif call.data == 'set_amount':
        msg = bot.send_message(call.message.chat.id, "လောင်းလိုသော ပမာဏများကို အစဉ်လိုက် စာဖြင့် ရိုက်ပို့ပါ (ဥပမာ - 100 300 900):")
        bot.register_next_step_handler(msg, save_bet_sequence)
    elif call.data == 'start_bot':
        cursor.execute("UPDATE users SET status = 1, current_step = 0 WHERE user_id = %s", (user_id,))
        conn.commit()
        bot.answer_callback_query(call.id, " Auto Bet စတင်ပါပြီ")
    elif call.data == 'stop_bot':
        cursor.execute("UPDATE users SET status = 0, current_step = 0 WHERE user_id = %s", (user_id,))
        conn.commit()
        bot.answer_callback_query(call.id, " Auto Bet ရပ်တန့်ပါပြီ")
    
    cursor.close()
    conn.close()

def save_bet_sequence(message):
    try:
        sequence = message.text.strip()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET bet_sequence = %s, current_step = 0 WHERE user_id = %s", (sequence, message.from_user.id))
        conn.commit()
        cursor.close()
        conn.close()
        bot.send_message(message.chat.id, f" Bet Sequence မှတ်သားပြီး- {sequence}", reply_markup=main_menu())
    except:
        bot.reply_to(message, " အမှားအယွင်းရှိပါသည်။")

def process_login(message):
    try:
        phone, password = message.text.split(':')
        res = requests.post("https://ckygjf6r.com/api/webapi/Login", json={"username": phone, "password": password}).json()
        if res['code'] == 0:
            token = res['data']['token']
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("INSERT INTO users (user_id, phone, token, bet_sequence) VALUES (%s, %s, %s, %s) ON CONFLICT (user_id) DO UPDATE SET token = %s",
                           (message.from_user.id, phone, token, "100 300 900", token))
            conn.commit()
            cursor.close()
            conn.close()
            bot.reply_to(message, " Login အောင်မြင်ပါပြီ။", reply_markup=main_menu())
    except:
        bot.reply_to(message, " Login မှားယွင်းနေပါသည်။")

# --- Auto Betting Engine (နိုင်လျှင် အစကပြန်စသော Logic ပါဝင်သည်) ---
def auto_bet_engine():
    last_processed_issue = ""
    while True:
        try:
            issue_res = requests.post("https://ckygjf6r.com/api/webapi/GetGameIssue", json={"typeId": 30}).json()
            if issue_res['code'] == 0:
                current_issue = issue_res['data']['issueNumber']
                
                if current_issue != last_processed_issue:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute("SELECT user_id, token, bet_sequence, current_step FROM users WHERE status = 1")
                    active_users = cursor.fetchall()

                    for uid, utoken, useq, ustep in active_users:
                        headers = {"Authorization": f"Bearer {utoken}"}
                        
                        # --- ၁။ အရင်ပွဲစဉ် နိုင်/ရှုံး စစ်ဆေးခြင်း ---
                        new_step = ustep
                        try:
                            result_res = requests.post("https://ckygjf6r.com/api/webapi/GetWinTheLotteryResult", 
                                                       json={"typeId": 30, "pageSize": 1}, headers=headers).json()
                            if result_res['code'] == 0 and result_res['data']['list']:
                                # status 1=Win, 2=Loss (API အပေါ်မူတည်၍ ပြင်နိုင်သည်)
                                if result_res['data']['list'][0]['status'] == 1:
                                    new_step = 0
                                else:
                                    new_step = ustep + 1
                        except: pass

                        # --- ၂။ လောင်းကြေးပမာဏတွက်ချက်ခြင်း ---
                        amounts = useq.split()
                        if new_step >= len(amounts): new_step = 0
                        final_bet = int(amounts[new_step])
                        
                        # --- ၃။ အမှန်တကယ်လောင်းခြင်း ---
                        bet_data = {"typeId": 30, "issuenumber": current_issue, "amount": final_bet, "betCount": 1, "gameType": 2, "selectType": 13, "timestamp": int(time.time())}
                        requests.post("https://ckygjf6r.com/api/webapi/GameBetting", json=bet_data, headers=headers)
                        
                        cursor.execute("UPDATE users SET current_step = %s WHERE user_id = %s", (new_step, uid))
                        conn.commit()
                    
                    cursor.close()
                    conn.close()
                    last_processed_issue = current_issue
            time.sleep(10)
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(5)

# --- Start System ---
if __name__ == "__main__":
    init_db()
    # Engine ကို Background မှာ Run မည်
    threading.Thread(target=auto_bet_engine, daemon=True).start()
    # Web Server ကို Background မှာ Run မည် (Render အတွက်)
    port = int(os.environ.get("PORT", 8080))
    threading.Thread(target=lambda: server.run(host='0.0.0.0', port=port)).start()
    # Bot Polling စတင်မည်
    bot.polling(none_stop=True)
