import os
import logging
import datetime
import shutil
import subprocess
import sys
import atexit
from pathlib import Path
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import config
from agents.cfo_agent import CFOAgent

# Set up logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Base Directory definition
BASE_DIR = Path(__file__).resolve().parent

# Initialize CFO Agent
cfo = CFOAgent()

# Global web server process
server_process = None

def cleanup_server():
    """Stops the background server.py process if running."""
    global server_process
    if server_process and server_process.poll() is None:
        logger.info("Stopping local dashboard server...")
        server_process.terminate()
        server_process.wait()
        logger.info("Local dashboard server stopped.")

# Register cleanup on program exit
atexit.register(cleanup_server)

async def reply_markdown(update: Update, text: str) -> None:
    """Helper to reply with Markdown and fallback to plain text if syntax errors occur."""
    try:
        await update.message.reply_text(text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Markdown parsing failed in reply, falling back to plain text. Error: {e}")
        # Clean markdown elements for better plain text readability
        clean_text = text.replace("**", "").replace("###", "").replace("##", "")
        await update.message.reply_text(clean_text)

async def send_markdown(bot, chat_id, text: str) -> None:
    """Helper to send message with Markdown and fallback to plain text if syntax errors occur."""
    try:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Markdown sending failed in job, falling back to plain text. Error: {e}")
        clean_text = text.replace("**", "").replace("###", "").replace("##", "")
        await bot.send_message(chat_id=chat_id, text=clean_text)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends a welcome message and saves the chat ID for scheduled reports."""
    chat_id = update.effective_chat.id
    
    # Save chat_id in master status so we can send weekly automatic updates
    status = config.load_master_status()
    status["chat_id"] = chat_id
    config.save_master_status(status)
    
    welcome_text = f"""
שלום זכר! 👔 אני סוכן ה-CFO האישי שלך.
המטרה שלי ושל צוות הסוכנים שלי היא להסיר ממך את הלחץ הפיננסי ולעזור לך לבנות דרך כלכלית נכונה ובטוחה.

**מה חדש במערכת?**
1. 📂 **תיקיית קליטה (Inbox):** התיקיות `01_קליטה_חדשה` ו-`02_ארכיון_מעובד` הוקמו בדרייב תחת "מחלקה פיננסית". כל קובץ שתניח בתיקיית הקליטה יעובד אוטומטית.
2. 🌐 **דאשבורד אישי:** האתר המעוצב שלך זמין בכתובת: `http://localhost:8050`. שם תוכל לראות גרפים, יעדים, חיזוי לסוף החודש ודוחות מנטור!
3. ⏰ **תזכורות שישי:** בכל יום שישי בשעה 12:00 אעבד את כל הקבצים שבתיקיית הקליטה, אעדכן את הדאשבורד ואשלח לך דוח. אם התיקייה ריקה, אשלח לך תזכורת. ב-13:00 אבצע בדיקה נוספת ואנדנד במידת הצורך.

**פקודות זמינות:**
* `/status` - קבלת דוח פיננסי מעודכן ברגע זה.
* `/scan` - סריקה ידנית של תיקיית `01_קליטה_חדשה` ועיבוד הקבצים מיד.
* `/help` - הסבר על קטגוריות ושימוש בבוט.
"""
    await reply_markdown(update, welcome_text)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends help information."""
    help_text = """
### 💡 מדריך לניהול התקציב שלך:

הקטגוריות והתקציבים החודשיים המעודכנים שלך (כולל מגבלת קניות הדוקה של ₪200):
* 🍕 **מזון ומסעדות (food):** סופרים, קניות מזון, משלוחים. תקציב: ₪1,000.
* 🚗 **תחבורה ורכב (transportation):** דלק, נסיעות, רכבות. תקציב: ₪350.
* 🎮 **פנאי ובידור (leisure):** בילויים, מנויים, בתי קפה. תקציב: ₪150.
* 🛍️ **קניות ופארם (shopping):** פארם, רשתות, בגדים. תקציב מבוקש: ₪200.
* 💸 **שונות (other):** הוצאות לא מוגדרות ותיקונים. תקציב: ₪400.

**טיפ עבודה מהיר:**
תוכל להעלות לכאן קבצים ותמונות ישירות, או להכניס אותם לתיקיית `01_קליטה_חדשה` בדרייב וללחוץ על פקודת `/scan` לסריקה מיידית!
"""
    await reply_markdown(update, help_text)

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sends current financial status report."""
    await update.message.reply_chat_action("typing")
    report = cfo.get_periodic_report()
    await reply_markdown(update, report)

async def scan_inbox_folder(context: ContextTypes.DEFAULT_TYPE) -> str:
    """Scans the 01_קליטה_חדשה directory, processes files, archives them, and returns summary."""
    inbox_dir = BASE_DIR / "מחלקה פיננסית" / "01_קליטה_חדשה"
    archive_dir = BASE_DIR / "מחלקה פיננסית" / "02_ארכיון_מעובד"
    
    inbox_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    files = [f for f in inbox_dir.iterdir() if f.is_file() and not f.name.startswith('.')]
    if not files:
        return ""
        
    logger.info(f"Folder scanner: Found {len(files)} files to process in Inbox.")
    detailed_reports = []
    processed_count = 0
    
    for f in files:
        file_ext = f.suffix.lower()
        logger.info(f"Processing file from Inbox: {f.name}")
        
        response = ""
        try:
            if file_ext == '.pdf':
                response = cfo.process_input(document_path=str(f))
                processed_count += 1
            elif file_ext in ['.jpg', '.jpeg', '.png', '.tiff']:
                response = cfo.process_input(image_path=str(f))
                processed_count += 1
            else:
                logger.warning(f"Unsupported file type in Inbox: {f.name}")
                continue
                
            # Move processed file to archive with timestamp
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            archive_name = f"{f.stem}_{timestamp}{f.suffix}"
            archive_path = archive_dir / archive_name
            
            shutil.move(str(f), str(archive_path))
            logger.info(f"Moved {f.name} to archive as {archive_name}")
            
            detailed_reports.append(f"📁 **קובץ מעובד: {f.name}**\n{response}\n")
            
        except Exception as e:
            logger.error(f"Error processing inbox file {f.name}: {e}")
            detailed_reports.append(f"❌ שגיאה בעיבוד {f.name}: {str(e)}")
            
    if processed_count > 0:
        return "\n---\n".join(detailed_reports)
    return ""

async def scan_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Manually triggers folder scan."""
    await update.message.reply_text("🔎 סורק את תיקיית הקליטה '01_קליטה_חדשה' כעת...")
    await update.message.reply_chat_action("typing")
    
    scan_report = await scan_inbox_folder(context)
    
    if scan_report:
        await reply_markdown(update, f"✅ **הסריקה הושלמה! הקבצים הבאים עובדו ואורכבו:**\n\n{scan_report}")
        weekly_report = cfo.get_periodic_report()
        await reply_markdown(update, f"📊 **הדאשבורד מעודכן. סיכום מצב שבועי מקיף:**\n\n{weekly_report}")
    else:
        await update.message.reply_text("📁 תיקיית הקליטה '01_קליטה_חדשה' ריקה כרגע. לא נמצאו קבצים חדשים לעיבוד.")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Processes textual transaction logs."""
    text = update.message.text
    await update.message.reply_chat_action("typing")
    
    response = cfo.process_input(text=text)
    await reply_markdown(update, response)

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Downloads photo and processes it."""
    await update.message.reply_text("🔎 קיבלתי את התמונה. הסוכן האנליסט מפענח את צילום המסך כעת...")
    await update.message.reply_chat_action("typing")
    
    photo_file = await update.message.photo[-1].get_file()
    
    temp_dir = BASE_DIR / "temp"
    temp_dir.mkdir(exist_ok=True)
    temp_path = temp_dir / f"screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    
    await photo_file.download_to_drive(str(temp_path))
    
    try:
        response = cfo.process_input(image_path=str(temp_path))
        await reply_markdown(update, response)
    except Exception as e:
        logger.error(f"Error processing screenshot: {e}")
        await update.message.reply_text("מצטער, נתקלתי בשגיאה בעת ניתוח צילום המסך. אנא ודא שהתמונה ברורה.")
    finally:
        if temp_path.exists():
            temp_path.unlink()

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Downloads PDF document and processes it."""
    doc = update.message.document
    mime_type = doc.mime_type
    
    if not (mime_type == "application/pdf" or doc.file_name.lower().endswith(".pdf")):
        await update.message.reply_text("מצטער, אני תומך כרגע בקריאת קבצי PDF בלבד (כמו דפי חשבון או פירוט כרטיס אשראי).")
        return
        
    await update.message.reply_text("🔎 קיבלתי את קובץ ה-PDF. הסוכן האנליסט מפענח את המסמך כעת...")
    await update.message.reply_chat_action("typing")
    
    doc_file = await doc.get_file()
    
    temp_dir = BASE_DIR / "temp"
    temp_dir.mkdir(exist_ok=True)
    temp_path = temp_dir / doc.file_name
    
    await doc_file.download_to_drive(str(temp_path))
    
    try:
        response = cfo.process_input(document_path=str(temp_path))
        await reply_markdown(update, response)
    except Exception as e:
        logger.error(f"Error processing document: {e}")
        await update.message.reply_text("מצטער, נתקלתי בשגיאה בעת ניתוח קובץ ה-PDF.")
    finally:
        if temp_path.exists():
            temp_path.unlink()

async def friday_reminder_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Scheduled job for Friday 12:00 PM. Scans folder, else sends reminder."""
    status = config.load_master_status()
    chat_id = status.get("chat_id")
    if not chat_id:
        logger.warning("No active chat_id stored in status. Reminder skipped.")
        return
        
    logger.info("Friday 12:00 PM reminder job triggered.")
    
    # 1. Run folder scan
    scan_report = await scan_inbox_folder(context)
    
    if scan_report:
        await send_markdown(context.bot, chat_id, f"📅 **עדכון שישי אוטומטי - עיבוד תיקיית קליטה:**\n\n{scan_report}")
        weekly_report = cfo.get_periodic_report()
        await send_markdown(context.bot, chat_id, f"📋 **סיכום מצב שבועי מקיף:**\n\n{weekly_report}")
    else:
        # Send reminder
        reminder_msg = """
📢 **זכר, הגיע הזמן לעדכון פיננסי שבועי!**
אנא העלה את צילומי המסך או דפי הפירוט מהבנק/אשראי לתיקיית `01_קליטה_חדשה` בדרייב או שלח אותם ישירות לכאן בבוט.
אני אמתין שעה ואבדוק שוב ב-13:00 כדי לעבד את הכל עבורך. 💸
"""
        await send_markdown(context.bot, chat_id, reminder_msg)

async def friday_nudge_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Scheduled job for Friday 1:00 PM. Processes uploads or sends nudge if still empty."""
    status = config.load_master_status()
    chat_id = status.get("chat_id")
    if not chat_id:
        return
        
    logger.info("Friday 13:00 PM check-back job triggered.")
    
    scan_report = await scan_inbox_folder(context)
    
    if scan_report:
        await send_markdown(context.bot, chat_id, f"📅 **עדכון שישי אוטומטי - עיבוד תיקיית קליטה (בדיקת 13:00):**\n\n{scan_report}")
        weekly_report = cfo.get_periodic_report()
        await send_markdown(context.bot, chat_id, f"📋 **סיכום מצב שבועי מקיף:**\n\n{weekly_report}")
    else:
        nudge_msg = """
🔔 **זכר, אני עדיין ממתין לנתונים השבועיים שלך...**
עידכון הנתונים עוזר לנו לשמור על התקציב, לצאת מהמינוס ולהגיע למטרות הכלכליות שהגדרת ללא לחץ. 
אנא העלה את הנתונים שלך כדי שאוכל לעדכן את הדאשבורד. מחכה לך!
"""
        await send_markdown(context.bot, chat_id, nudge_msg)

def main() -> None:
    """Starts the bot application and serves the dashboard backend."""
    global server_process
    
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not set. Please update the .env file.")
        print("Error: TELEGRAM_BOT_TOKEN is missing. Please define it in your .env file.")
        return
        
    # Start the web server in a subprocess
    try:
        server_path = BASE_DIR / "server.py"
        server_process = subprocess.Popen([sys.executable, str(server_path)], cwd=str(BASE_DIR))
        logger.info(f"Local dashboard server launched as subprocess (PID: {server_process.pid}) on port 8050.")
    except Exception as e:
        logger.error(f"Failed to start local dashboard server: {e}")

    # Build the Application
    application = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    # Add handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("report", status_command))
    application.add_handler(CommandHandler("scan", scan_command))
    
    # Handle text messages
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    
    # Handle photo messages
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    
    # Handle document messages
    application.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    # Setup JobQueue for Friday automations (Israel timezone UTC+3)
    if application.job_queue:
        time_12 = datetime.time(hour=12, minute=0, second=0, tzinfo=datetime.timezone(datetime.timedelta(hours=3)))
        application.job_queue.run_daily(
            friday_reminder_job,
            time=time_12,
            days=(4,)
        )
        
        time_13 = datetime.time(hour=13, minute=0, second=0, tzinfo=datetime.timezone(datetime.timedelta(hours=3)))
        application.job_queue.run_daily(
            friday_nudge_job,
            time=time_13,
            days=(4,)
        )
        logger.info("Friday automation jobs successfully registered at 12:00 and 13:00 (Israel Time).")

    # Start polling
    logger.info("Starting bot polling...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
