import os
import json
import csv
import io
import re
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import requests
import assemblyai as aai
from datetime import datetime
from flask import Flask, request, Response
from twilio.twiml.messaging_response import MessagingResponse

app = Flask(__name__)

# --- 🔐 CONFIGURATION ---
# NOTE: We no longer have a single SHEET_NAME. We use the Master Config.
MASTER_SHEET_NAME = 'Bot_Master_Config' 
DAILY_TARGET = 15  
MY_RENDER_URL = "https://mr-bot-live.onrender.com" 

# KEYS
TWILIO_SID = os.environ.get("TWILIO_SID")
TWILIO_AUTH = os.environ.get("TWILIO_AUTH")
ASSEMBLYAI_KEY = os.environ.get("ASSEMBLYAI_KEY")

# --- 🤖 CONNECT TO GOOGLE SHEETS ---
def get_gspread_client():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    if os.path.exists("credentials.json"):
        creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
    else:
        json_creds = os.environ.get("GOOGLE_CREDENTIALS")
        if json_creds:
            creds_dict = json.loads(json_creds)
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
        else:
            return None
    return gspread.authorize(creds)

# --- 🚦 THE ROUTER (New Feature) ---
def get_user_sheet(user_phone):
    """
    1. Connects to Master Config.
    2. Finds the user's phone number.
    3. Grabs the Sheet ID for their company.
    4. Opens and returns THAT specific sheet.
    """
    try:
        client = get_gspread_client()
        # Open the Master Config Sheet
        master = client.open(MASTER_SHEET_NAME).sheet1
        
        # Search for the phone number (Column A)
        # We expect the Master Sheet phone to be clean: 919876543210
        cell = master.find(user_phone) 
        
        # Get Sheet ID from Column C (Row is cell.row, Col is 3)
        target_sheet_id = master.cell(cell.row, 3).value
        
        # Open the specific Client Sheet by ID
        return client.open_by_key(target_sheet_id).sheet1
    except Exception as e:
        print(f"Auth Error: {e}")
        return None # User not found or error

# --- 🎤 VOICE HANDLING ---
if ASSEMBLYAI_KEY:
    aai.settings.api_key = ASSEMBLYAI_KEY
    transcriber = aai.Transcriber()

def handle_voice_note(media_url):
    try:
        response = requests.get(media_url, auth=(TWILIO_SID, TWILIO_AUTH))
        filename = "voice_message.ogg"
        with open(filename, 'wb') as f: f.write(response.content)
        transcript = transcriber.transcribe(filename)
        if os.path.exists(filename): os.remove(filename)
        return transcript.text
    except: return ""

# --- 📥 CSV DOWNLOAD ROUTE ---
@app.route("/download_csv")
def download_csv():
    # Note: For download, we'd need to know WHO is asking. 
    # For simplicity, this basic link might need an upgrade later to support multi-tenant security.
    return "Please use the WhatsApp /download command to get your specific link."

# --- 💬 MAIN BOT LOGIC ---
@app.route("/bot", methods=['POST'])
def bot():
    incoming_msg = request.values.get('Body', '').lower().strip()
    sender_id = request.values.get('From', '').replace('whatsapp:', '')
    media_url = request.values.get('MediaUrl0') 
    
    # Clean ID for matching (Removes + and spaces) -> e.g., 919876543210
    my_id_clean = sender_id.replace('+', '').replace(' ', '')

    resp = MessagingResponse()
    msg = resp.message()

    # --- 🔒 AUTHENTICATION CHECK ---
    # Before doing ANYTHING, check if user exists in Master Config
    sheet = get_user_sheet(my_id_clean)
    
    if sheet is None:
        msg.body("🚫 *Access Denied*\nYour number is not registered in the system.\nPlease contact your Manager or Admin to get access.")
        return str(resp)

    # ----------------------------------------
    # IF WE PASS HERE, THE USER IS VERIFIED ✅
    # ----------------------------------------

    # 1. Voice Processing
    if media_url:
        msg.body("🎤 Processing voice...")
        incoming_msg = handle_voice_note(media_url).lower().strip()
        incoming_msg = incoming_msg.replace('.', '').replace('daughter', 'doctor').replace('dr.', 'doctor')

    # --- COMMAND: START / HELLO ---
    if incoming_msg in ['/start', 'start', 'hi', 'hello']:
        msg.body(
            "👋 *Medical Rep Bot Online*\n"
            "✅ You are logged in.\n\n"
            "🚀 *Quick Commands:*\n"
            "• `Dr Name Product Qty` (Log Visit)\n"
            "• `Tea 20 rs` (Log Expense)\n"
            "• `/summary` (Dashboard)\n"
            "• `/help` (Manual)"
        )

    # --- COMMAND: HELP ---
    elif incoming_msg in ['/help', 'help', 'commands']:
        msg.body(
            "📚 *Bot Command Manual*\n\n"
            "📝 *Data Entry:*\n"
            "• `Dr Ravi Dolo 50` → Logs visit\n"
            "• `Petrol 500 rs` → Logs expense\n"
            "• `/note Met Stockist` → General note\n\n"
            "📊 *Analysis:*\n"
            "• `/report` → List today's visits\n"
            "• `/summary` → Totals\n"
            "• `/target` → Progress bar\n"
            "• `/stats` → Top Doctors\n"
            "• `/delete last` → Undo mistake"
        )

    # --- COMMAND: SUMMARY ---
    elif '/summary' in incoming_msg:
        try:
            rows = sheet.get_all_values()
            today = datetime.now().strftime("%Y-%m-%d")
            visit_count = 0
            total_expense = 0
            
            for row in rows[1:]:
                if len(row) > 2:
                    # No need to filter by phone anymore, sheet is already Company specific!
                    # But we check date
                    if str(row[0]) == today:
                        remarks = str(row[5]).lower()
                        product = str(row[4]).lower()
                        if "expense" not in remarks and "rs" not in remarks and "general note" not in str(row[3]).lower():
                            visit_count += 1
                        if 'rs' in remarks or 'rs' in product or 'expense' in remarks:
                            nums = re.findall(r'\d+', product + " " + remarks)
                            if nums: total_expense += int(nums[0])

            msg.body(f"📊 *Today's Summary*\n🗓️ {today}\n\n👨‍⚕️ Visits: *{visit_count}*\n💸 Expenses: *₹{total_expense}*")
        except Exception as e: msg.body(str(e))

    # --- COMMAND: TARGET ---
    elif '/target' in incoming_msg:
        try:
            rows = sheet.get_all_values()
            today = datetime.now().strftime("%Y-%m-%d")
            visits = 0
            for row in rows[1:]:
                if len(row) > 2 and str(row[0]) == today:
                    remarks = str(row[5]).lower()
                    if "expense" not in remarks and "rs" not in remarks and "general note" not in str(row[3]).lower():
                        visits += 1
            percent = min(int((visits / DAILY_TARGET) * 100), 100)
            bars = int(percent / 10)
            progress = "▓" * bars + "░" * (10 - bars)
            msg.body(f"🎯 *Target: {DAILY_TARGET}*\n{progress} {percent}%\nDone: {visits}")
        except Exception as e: msg.body(str(e))

    # --- COMMAND: NOTE ---
    elif '/note' in incoming_msg:
        note_text = incoming_msg.replace('/note', '').strip().capitalize()
        if note_text:
            try:
                now = datetime.now()
                sheet.append_row([now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"), sender_id, "General Note", "-", note_text])
                msg.body(f"📝 *Note Saved*")
            except Exception as e: msg.body(str(e))
        else: msg.body("⚠️ Type a note. Ex: `/note Meeting Boss`")

    # --- COMMAND: DELETE LAST ---
    elif 'delete last' in incoming_msg:
        try:
            rows = sheet.get_all_values()
            # Since the sheet is now specific to the company, we delete the last row added by THIS user
            # (or simply the last row if we assume personal sheets, but stick to checking Sender for safety)
            deleted = False
            for i in range(len(rows) - 1, 0, -1): 
                row = rows[i]
                if len(row) > 2:
                    sheet_phone = str(row[2]).replace('+', '').replace(' ', '')
                    if my_id_clean in sheet_phone:
                        sheet.delete_rows(i + 1)
                        msg.body(f"🗑️ *Deleted:* {row[3]}")
                        deleted = True
                        break
            if not deleted: msg.body("⚠️ No entries found.")
        except Exception as e: msg.body(f"⚠️ Error: {str(e)}")

    # --- COMMAND: STATS ---
    elif '/stats' in incoming_msg or 'stats' in incoming_msg:
        try:
            rows = sheet.get_all_values()
            doctor_counts = {}
            for row in rows[1:]:
                if len(row) > 3:
                    doc_name = row[3]
                    if "Dr" in doc_name or "Doctor" in doc_name:
                        doctor_counts[doc_name] = doctor_counts.get(doc_name, 0) + 1
            if not doctor_counts: msg.body("📊 No stats yet.")
            else:
                sorted_docs = sorted(doctor_counts.items(), key=lambda x: x[1], reverse=True)[:3]
                summary = "🏆 *Top Doctors:*"
                for doc, count in sorted_docs: summary += f"\n- {doc}: {count}"
                msg.body(summary)
        except Exception as e: msg.body(str(e))

    # --- COMMAND: REPORT ---
    elif '/report' in incoming_msg or 'report' in incoming_msg:
        try:
            rows = sheet.get_all_values()
            today = datetime.now().strftime("%Y-%m-%d")
            summary = f"📊 *Report*\n"
            count = 0
            for row in rows[1:]:
                 if len(row) > 2 and str(row[0]) == today: # Filter by Date
                     # Filter by User ID (Optional in multi-tenant, but good for privacy if multiple reps share one company sheet)
                    sheet_phone = str(row[2]).replace('+', '').replace(' ', '')
                    if my_id_clean in sheet_phone:
                        summary += f"\n- {row[3]}: {row[4]}"
                        count += 1
            if count == 0: msg.body("No visits today.")
            else: msg.body(summary)
        except Exception as e: msg.body(str(e))

    # --- DEFAULT: DATA ENTRY ---
    else:
        parts = incoming_msg.split()
        if len(parts) >= 3:
            val_last = parts[-1]          
            val_product = parts[-2].title() 
            val_doctor = " ".join(parts[:-2]).title() 
            remarks = f"{val_last} (Expense)" if 'rs' in val_last else val_last 
            
            if 'rs' not in val_last:
                if "doctor" not in val_doctor.lower() and "dr" not in val_doctor.lower():
                    val_doctor = "Dr " + val_doctor
                val_doctor = val_doctor.replace("Doctor", "Dr")
            
            try:
                now = datetime.now()
                sheet.append_row([now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"), sender_id, val_doctor, val_product, remarks])
                msg.body(f"✅ *Saved!*\n👨‍⚕️ {val_doctor}\n💊 {val_product}\n📝 {remarks}")
            except Exception as e: msg.body(f"⚠️ Save Error: {str(e)}")
        else:
            if not media_url: msg.body("🤔 Invalid format. Type `/help`.")

    return str(resp)

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)