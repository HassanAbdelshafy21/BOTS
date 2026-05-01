import telebot
import gspread
from google.oauth2.service_account import Credentials
import os

# --- CONFIGURATION ---
API_TOKEN = '8123937605:AAFLW0IRlxRabx5lEH1WWGLyjxRZggCyp84'
SHEET_ID = '14_VO-gZQbQtyTeMAju5ZzXy5yPCdQZ70Om6fTuPafEI'
CREDS_FILE = 'Database-creds.json'

# --- COLUMNS SETTINGS ---
COL_SRL = "SRL"
COL_NAME = "Student's Name"
COL_SCORE = "Score (10)"
COL_EXAMINER = "Examiner"

# 1. SECURITY & NAMES
AUTHORIZED_USERS = {
    1628686395: "Hassan",
    6294584118: "Dr.Mohab",
    1128290362: "Ghareeb",
    755779433: "Karen",
    1074566720: "Omnia",
}


bot = telebot.TeleBot(API_TOKEN)
pending_confirmations = {}

print("Bot is starting...")

def connect_to_sheet():
    if not os.path.exists(CREDS_FILE):
        return None, "⚠️ Error: 'Database-creds.json' file not found."

    try:
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_file(CREDS_FILE, scopes=scopes)
        client = gspread.authorize(creds)
        sheet = client.open_by_key(SHEET_ID).sheet1
        return sheet, None
    except Exception as e:
        print(f"DEBUG Connection Error: {e}")
        return None, f"⚠️ Connection Error: {str(e)}"

def get_sheet_context():
    sheet, error = connect_to_sheet()
    if error: return None, None, None, None, error

    try:
        all_rows = sheet.get_all_values()
    except Exception as e:
        return None, None, None, None, f"⚠️ API Error: {e}"

    header_row_index = -1
    headers = []

    def normalize(s):
        return s.replace('’', "'").replace('‘', "'").strip().lower()

    for i, row in enumerate(all_rows[:15]):
        normalized_row = [normalize(cell) for cell in row]
        if normalize(COL_NAME) in normalized_row and normalize(COL_SRL) in normalized_row:
            header_row_index = i
            headers = row
            break

    if header_row_index == -1:
        return None, None, None, None, f"⚠️ Error: Could not find header row containing '{COL_NAME}'."

    return sheet, all_rows, header_row_index, headers, None

def find_student(search_query):
    sheet, all_rows, header_idx, headers, error = get_sheet_context()
    if error: return {"error": error}

    search_query = str(search_query).strip().lower()

    def normalize(s):
        return s.replace(''', "'").replace(''', "'").strip().lower()

    norm_headers = [normalize(h) for h in headers]
    try:
        srl_col_idx = norm_headers.index(normalize(COL_SRL))
        name_col_idx = norm_headers.index(normalize(COL_NAME))
    except ValueError:
        return {"error": "⚠️ Required columns missing in header."}

    data_rows = all_rows[header_idx + 1:]
    found_data = None

    for i, row in enumerate(data_rows):
        serial = row[srl_col_idx] if len(row) > srl_col_idx else ""
        name = row[name_col_idx] if len(row) > name_col_idx else ""

        if str(serial).strip() == search_query or str(name).strip().lower().startswith(search_query):
            actual_row_num = header_idx + 2 + i
            found_data = {
                "row_num": actual_row_num,
                "name": name,
                "full_row": row,
                "headers": headers
            }
            break

    if not found_data:
        return {"error": "❌ Student not found."}

    return found_data

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    if message.from_user.id not in AUTHORIZED_USERS:
        bot.reply_to(message, "⛔ Unauthorized.")
        return
    bot.reply_to(message, f"👋 **Hello {AUTHORIZED_USERS[message.from_user.id]}**\n\n"
                          "**Commands:**\n"
                          "1. `Name` or `SRL` -> View Score\n"
                          "2. `Name 10` -> Set Score to 10\n"
                          "3. `del SRL` -> Delete Score")

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    user_id = message.from_user.id

    if user_id not in AUTHORIZED_USERS:
        bot.reply_to(message, "⛔ Access Denied.")
        return

    examiner_name = AUTHORIZED_USERS[user_id]
    text = message.text.strip()
    parts = text.split()

    # ---------------------------------------------------------
    # HANDLE PENDING CONFIRMATIONS (Y/N)
    # ---------------------------------------------------------
    if user_id in pending_confirmations:
        data = pending_confirmations[user_id]

        if text.lower() == 'y':
            sheet, error = connect_to_sheet()
            if not sheet:
                bot.reply_to(message, error)
                del pending_confirmations[user_id]
                return

            try:
                if data['action'] == 'delete':
                    bot.reply_to(message, "🗑️ Deleting...")
                    sheet.update_cell(data['row'], data['col_score'], "")
                    if data['col_examiner']:
                        sheet.update_cell(data['row'], data['col_examiner'], "")
                    bot.reply_to(message, f"✅ **Deleted!**\nRemoved score for {data['student']}")

                elif data['action'] == 'update':
                    bot.reply_to(message, "🔄 Updating...")
                    sheet.update_cell(data['row'], data['col_score'], data['new_score'])
                    if data['col_examiner']:
                        sheet.update_cell(data['row'], data['col_examiner'], examiner_name)
                    bot.reply_to(message, f"✅ **Saved!**\n🎓 {data['student']}\n📝 Score: {data['new_score']}")

            except Exception as e:
                bot.reply_to(message, f"⚠️ Google Sheets Error: {e}")

            del pending_confirmations[user_id]

        elif text.lower() == 'n':
            bot.reply_to(message, "❌ Operation cancelled.")
            del pending_confirmations[user_id]
        else:
            bot.reply_to(message, "⚠️ Please reply with **'y'** or **'n'**.")
        return

    # ---------------------------------------------------------
    # DETECT COMMANDS (DELETE vs UPDATE vs SEARCH)
    # ---------------------------------------------------------

    command = parts[0].lower()

    # === DELETE MODE ===
    if command == 'del':
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Usage: `del <SRL>` or `del <Name>`")
            return

        query = " ".join(parts[1:])

        bot.send_chat_action(message.chat.id, 'typing')
        result = find_student(query)

        if "error" in result:
            bot.reply_to(message, result["error"])
            return

        headers = result['headers']
        norm_h = [h.replace('’', "'").replace('‘', "'").strip().lower() for h in headers]
        try:
            col_score_idx = norm_h.index(COL_SCORE.lower()) + 1
        except:
            bot.reply_to(message, f"⚠️ Column '{COL_SCORE}' missing.")
            return
        col_exam_idx = norm_h.index(COL_EXAMINER.lower()) + 1 if COL_EXAMINER.lower() in norm_h else None

        msg = (f"🗑️ **CONFIRM DELETE?**\n\n"
               f"🎓 Student: {result['name']}\n"
               f"⚠️ This will wipe the Score.\n\n"
               f"Reply **y** to confirm.")

        pending_confirmations[user_id] = {
            "action": "delete",
            "student": result['name'],
            "row": result['row_num'],
            "col_score": col_score_idx,
            "col_examiner": col_exam_idx
        }
        bot.reply_to(message, msg)
        return

    # === UPDATE MODE ===
    new_score_val = 0.0
    is_update = False

    if len(parts) > 1:
        try:
            new_score_val = float(parts[-1])
            is_update = True
        except ValueError:
            is_update = False

    if is_update:
        if new_score_val < 0 or new_score_val > 10:
            bot.reply_to(message, "❌ Score must be between 0 and 10.")
            return

        student_query = " ".join(parts[:-1])

        bot.send_chat_action(message.chat.id, 'typing')
        result = find_student(student_query)

        if "error" in result:
            bot.reply_to(message, result["error"])
            return

        headers = result['headers']
        norm_h = [h.replace(''', "'").replace(''', "'").strip().lower() for h in headers]
        try:
            col_score_idx = norm_h.index(COL_SCORE.lower()) + 1
        except:
            bot.reply_to(message, f"⚠️ Column '{COL_SCORE}' missing.")
            return
        col_exam_idx = norm_h.index(COL_EXAMINER.lower()) + 1 if COL_EXAMINER.lower() in norm_h else None

        full_row = result['full_row']
        current_score = full_row[col_score_idx - 1] if len(full_row) >= col_score_idx else ""
        current_examiner = full_row[col_exam_idx - 1] if col_exam_idx and len(full_row) >= col_exam_idx else "Unknown"

        conf_data = {
            "action": "update",
            "student": result['name'],
            "row": result['row_num'],
            "col_score": col_score_idx,
            "col_examiner": col_exam_idx,
            "new_score": new_score_val
        }

        if str(current_score).strip() != "":
            msg = (f"⚠️ **Score Already Exists!**\n"
                   f"🎓 {result['name']}\n"
                   f"🔢 Current: {current_score} (by {current_examiner})\n"
                   f"➡️ Change to **{new_score_val}**? (y/n)")
            pending_confirmations[user_id] = conf_data
            bot.reply_to(message, msg)
        else:
            sheet, error = connect_to_sheet()
            try:
                sheet.update_cell(conf_data['row'], conf_data['col_score'], conf_data['new_score'])
                if conf_data['col_examiner']:
                    sheet.update_cell(conf_data['row'], conf_data['col_examiner'], examiner_name)
                bot.reply_to(message, f"✅ **Saved!**\n🎓 {result['name']}\n📝 Score: {new_score_val}")
            except Exception as e:
                bot.reply_to(message, f"⚠️ Write error: {e}")

    # === SEARCH MODE ===
    else:
        bot.send_chat_action(message.chat.id, 'typing')
        result = find_student(text)
        if "error" in result:
            bot.reply_to(message, result["error"])
            return

        headers = result['headers']
        norm_h = [h.replace(''', "'").replace(''', "'").strip().lower() for h in headers]
        try:
            score_idx = norm_h.index(COL_SCORE.lower())
            score_mark = result['full_row'][score_idx] if len(result['full_row']) > score_idx else "Not set"
        except:
            score_mark = "Col Missing"

        bot.reply_to(message, f"🔎 **Student Found**\n\n"
                              f"🎓 Name: {result['name']}\n"
                              f"📝 Score (10): **{score_mark}**")

print("Bot is running...")
bot.infinity_polling()
