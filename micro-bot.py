import telebot
import gspread
from google.oauth2.service_account import Credentials
import os

# --- CONFIGURATION ---
API_TOKEN = '8170251940:AAFrOZWnjXO1E46U1gGizNWMofUU8G1ZJ_g'
SHEET_ID = '17z9oDHMSUqDGXr9Qt-K7_I6hhCDb03XF5V_fEsbZPCc'
CREDS_FILE = 'micro-creds.json'

# --- COLUMNS SETTINGS ---
# The exact names of the headers in your Google Sheet
COL_SRL = "SRL"
COL_NAME = "Student's Name"
COL_PRACTICAL = "Practical"
COL_EXAMINER = "Examiner"
COL_MIDTERM = "MidTerm (20)"

# 1. SECURITY & NAMES
# Map the Telegram ID to the Real Name of the teacher.
# The bot will use THIS name when writing to the sheet.
AUTHORIZED_USERS = {
    1628686395: "Hassan", 
    6294584118: "Dr.Mohab",
    1128290362: "Ghareeb",
    1113501242: "Habiba",
    710385116: "Rehab",
    755779433: "Karen",
    1074566720: "Omnia",
    1133550271: "Razan",
}


bot = telebot.TeleBot(API_TOKEN)
pending_confirmations = {}

print("🤖 Bot is starting...")

def connect_to_sheet():
    """Connects to Google Sheets and returns the worksheet object."""
    if not os.path.exists(CREDS_FILE):
        return None, "⚠️ Error: 'creds.json' file not found."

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
    """
    Fetches all data and dynamically finds the header row.
    Returns: (sheet_obj, all_rows, header_row_index, header_list, error_msg)
    """
    sheet, error = connect_to_sheet()
    if error: return None, None, None, None, error
    
    try:
        all_rows = sheet.get_all_values()
    except Exception as e:
        return None, None, None, None, f"⚠️ API Error: {e}"

    # DYNAMIC HEADER SEARCH
    header_row_index = -1
    headers = []
    
    # Search first 15 rows for the headers
    for i, row in enumerate(all_rows[:15]):
        if COL_NAME in row and COL_SRL in row:
            header_row_index = i
            headers = row
            break
            
    if header_row_index == -1:
        return None, None, None, None, f"⚠️ Error: Could not find header row containing '{COL_NAME}'."

    return sheet, all_rows, header_row_index, headers, None

def find_student(search_query):
    """
    Finds a student and returns their details and specific coordinate indices.
    This was the missing function causing your error!
    """
    sheet, all_rows, header_idx, headers, error = get_sheet_context()
    if error: return {"error": error}

    search_query = str(search_query).strip().lower()
    
    try:
        srl_col_idx = headers.index(COL_SRL)
        name_col_idx = headers.index(COL_NAME)
    except ValueError:
        return {"error": "⚠️ specific columns missing in header."}

    # Data starts after the header row
    data_rows = all_rows[header_idx + 1:]

    found_data = None
    
    for i, row in enumerate(data_rows):
        # Safe access in case row is empty
        serial = row[srl_col_idx] if len(row) > srl_col_idx else ""
        name = row[name_col_idx] if len(row) > name_col_idx else ""

        # Check for SRL match or Name match
        if str(serial).strip() == search_query or str(name).strip().lower().startswith(search_query):
            # Calculate actual Google Sheet Row Number (1-based)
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
                          "1. `Name` or `SRL` -> View Midterm Mark\n"
                          "2. `Name 10` -> Set Practical Mark to 10\n"
                          "3. `del SRL` -> Delete Practical Mark")

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    user_id = message.from_user.id
    
    # 1. AUTH CHECK
    if user_id not in AUTHORIZED_USERS:
        bot.reply_to(message, "⛔ Access Denied.")
        return
    
    examiner_name = AUTHORIZED_USERS[user_id]
    text = message.text.strip()
    parts = text.split()

    # ---------------------------------------------------------
    # 2. HANDLE PENDING CONFIRMATIONS (Y/N)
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
                    # Update with empty strings to clear
                    sheet.update_cell(data['row'], data['col_mark'], "") 
                    if data['col_examiner']:
                        sheet.update_cell(data['row'], data['col_examiner'], "")
                    bot.reply_to(message, f"✅ **Deleted!**\nRemoved mark for {data['student']}")

                elif data['action'] == 'update':
                    bot.reply_to(message, "🔄 Updating...")
                    sheet.update_cell(data['row'], data['col_mark'], data['new_mark'])
                    if data['col_examiner']:
                        sheet.update_cell(data['row'], data['col_examiner'], examiner_name)
                    bot.reply_to(message, f"✅ **Saved!**\n🎓 {data['student']}\n📝 Practical: {data['new_mark']}")
            
            except Exception as e:
                bot.reply_to(message, f"⚠️ Google Sheets Error: {e}")
            
            # Clear pending state
            del pending_confirmations[user_id]
            
        elif text.lower() == 'n':
            bot.reply_to(message, "❌ Operation cancelled.")
            del pending_confirmations[user_id]
        else:
            bot.reply_to(message, "⚠️ Please reply with **'y'** or **'n'**.")
        return

    # ---------------------------------------------------------
    # 3. DETECT COMMANDS (DELETE vs UPDATE vs SEARCH)
    # ---------------------------------------------------------
    
    command = parts[0].lower() # first word
    
    # === DELETE MODE (del <search>) ===
    if command == 'del':
        if len(parts) < 2:
            bot.reply_to(message, "⚠️ Usage: `del <SRL>` or `del <Name>`")
            return
            
        query = " ".join(parts[1:]) # Get everything after 'del'
        
        bot.send_chat_action(message.chat.id, 'typing')
        result = find_student(query)
        
        if "error" in result:
            bot.reply_to(message, result["error"])
            return

        # Get Columns
        headers = result['headers']
        try:
            col_prac_idx = headers.index(COL_PRACTICAL) + 1
        except:
            bot.reply_to(message, f"⚠️ Column '{COL_PRACTICAL}' missing.")
            return
        col_exam_idx = headers.index(COL_EXAMINER) + 1 if COL_EXAMINER in headers else None

        # Confirm Deletion
        msg = (f"🗑️ **CONFIRM DELETE?**\n\n"
               f"🎓 Student: {result['name']}\n"
               f"⚠️ This will wipe the Practical mark.\n\n"
               f"Reply **y** to confirm.")
        
        pending_confirmations[user_id] = {
            "action": "delete",
            "student": result['name'],
            "row": result['row_num'],
            "col_mark": col_prac_idx,
            "col_examiner": col_exam_idx
        }
        bot.reply_to(message, msg)
        return

    # === UPDATE MODE (Name <number>) ===
    # Check if last part is a number
    new_mark_val = 0.0
    is_update = False
    
    if len(parts) > 1:
        try:
            new_mark_val = float(parts[-1])
            is_update = True
        except ValueError:
            is_update = False

    if is_update:
        if new_mark_val < 0 or new_mark_val > 10:
            bot.reply_to(message, "❌ Mark must be between 0 and 10.")
            return

        student_query = " ".join(parts[:-1]) # Name part
        
        bot.send_chat_action(message.chat.id, 'typing')
        result = find_student(student_query)

        if "error" in result:
            bot.reply_to(message, result["error"])
            return

        headers = result['headers']
        try:
            col_prac_idx = headers.index(COL_PRACTICAL) + 1
        except:
            bot.reply_to(message, f"⚠️ Column '{COL_PRACTICAL}' missing.")
            return
        col_exam_idx = headers.index(COL_EXAMINER) + 1 if COL_EXAMINER in headers else None
        
        # Check existing mark
        full_row = result['full_row']
        current_mark = full_row[col_prac_idx - 1] if len(full_row) >= col_prac_idx else ""
        current_examiner = full_row[col_exam_idx - 1] if col_exam_idx and len(full_row) >= col_exam_idx else "Unknown"

        conf_data = {
            "action": "update",
            "student": result['name'],
            "row": result['row_num'],
            "col_mark": col_prac_idx,
            "col_examiner": col_exam_idx,
            "new_mark": new_mark_val
        }

        # If mark exists, ask for confirmation
        if str(current_mark).strip() != "":
            msg = (f"⚠️ **Mark Already Exists!**\n"
                   f"🎓 {result['name']}\n"
                   f"🔢 Current: {current_mark} (by {current_examiner})\n"
                   f"➡️ Change to **{new_mark_val}**? (y/n)")
            pending_confirmations[user_id] = conf_data
            bot.reply_to(message, msg)
        else:
            # Immediate write if empty (or you can force confirm here too)
            sheet, error = connect_to_sheet()
            try:
                sheet.update_cell(conf_data['row'], conf_data['col_mark'], conf_data['new_mark'])
                if conf_data['col_examiner']:
                    sheet.update_cell(conf_data['row'], conf_data['col_examiner'], examiner_name)
                bot.reply_to(message, f"✅ **Saved!**\n🎓 {result['name']}\n📝 Practical: {new_mark_val}")
            except Exception as e:
                bot.reply_to(message, f"⚠️ Write error: {e}")

    # === SEARCH MODE (Just Name or SRL) ===
    else:
        bot.send_chat_action(message.chat.id, 'typing')
        result = find_student(text)
        if "error" in result:
            bot.reply_to(message, result["error"])
            return

        headers = result['headers']
        try:
            mid_idx = headers.index(COL_MIDTERM)
            mid_mark = result['full_row'][mid_idx] if len(result['full_row']) > mid_idx else "N/A"
        except:
            mid_mark = "Col Missing"
            
        try:
            prac_idx = headers.index(COL_PRACTICAL)
            prac_mark = result['full_row'][prac_idx] if len(result['full_row']) > prac_idx else "Not set"
        except:
            prac_mark = "Col Missing"

        bot.reply_to(message, f"🔎 **Student Found**\n\n"
                              f"🎓 Name: {result['name']}\n"
                              f"📊 MidTerm: **{mid_mark}**\n"
                              f"📝 Practical: **{prac_mark}**")

print("✅ Bot is running...")
bot.infinity_polling()