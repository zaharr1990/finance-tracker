import os
import sys
import time
import shutil
import datetime
import asyncio
from pathlib import Path
import config
from agents.cfo_agent import CFOAgent
import telegram

# Configure stdout/stderr to use utf-8 to prevent encoding errors on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# Initialize CFO Agent
cfo = CFOAgent()

# Directories
BASE_DIR = Path(__file__).resolve().parent
inbox_dir = BASE_DIR / "מחלקה פיננסית" / "01_קליטה_חדשה"
archive_dir = BASE_DIR / "מחלקה פיננסית" / "02_ארכיון_מעובד"

inbox_dir.mkdir(parents=True, exist_ok=True)
archive_dir.mkdir(parents=True, exist_ok=True)

async def send_telegram_message(text: str):
    """Sends a message to the user on Telegram."""
    token = config.TELEGRAM_BOT_TOKEN
    status = config.load_master_status()
    chat_id = status.get("chat_id", 547664398)
    
    if not token:
        print("Telegram bot token is missing in .env.")
        return
        
    print(f"Sending message to Telegram chat {chat_id}...")
    try:
        bot = telegram.Bot(token=token)
        async with bot:
            # Handle long messages by splitting
            if len(text) > 4000:
                for i in range(0, len(text), 4000):
                    await bot.send_message(chat_id=chat_id, text=text[i:i+4000])
            else:
                await bot.send_message(chat_id=chat_id, text=text)
        print("Telegram message sent successfully.")
    except Exception as e:
        print(f"Error sending Telegram message: {e}")

def process_file_with_retry(file_path: Path):
    """Processes a single file (PDF or Image) with retry logic for rate limits."""
    retries = 5
    file_ext = file_path.suffix.lower()
    while retries > 0:
        try:
            print(f"\n[{datetime.datetime.now().strftime('%H:%M:%S')}] Processing: {file_path.name}")
            if file_ext == '.pdf':
                response = cfo.process_input(document_path=str(file_path))
            elif file_ext in ['.jpg', '.jpeg', '.png', '.tiff']:
                response = cfo.process_input(image_path=str(file_path))
            else:
                return f"Unsupported file type: {file_path.name}", False
                
            print(f"Successfully processed: {file_path.name}")
            return response, True
        except Exception as e:
            err_msg = str(e)
            print(f"Error processing {file_path.name}: {err_msg}")
            
            is_rate_limit = any(term in err_msg.lower() for term in ["429", "quota", "limit", "exhausted", "resourceexhausted"])
            if is_rate_limit:
                print(f"Rate limit / Quota exceeded. Waiting 60 seconds before retry. Retries left: {retries}")
                time.sleep(60)
                retries -= 1
            else:
                print(f"Non-rate-limit error. Retrying in 10 seconds. Retries left: {retries}")
                time.sleep(10)
                retries -= 1
                
    return f"Failed to process {file_path.name} after 5 retries.", False

async def main():
    print("=== Starting Batch Processing of Inbox Files ===")
    
    # 1. List all files in the inbox
    files = list(inbox_dir.iterdir())
    if not files:
        print("Inbox folder is empty. Nothing to process.")
        await send_telegram_message("📁 תיקיית הקליטה ריקה. לא נמצאו קבצים חדשים לעיבוד.")
        return
        
    print(f"Found {len(files)} total files in inbox.")
    
    # Filter for supported files (PDF and images)
    supported_extensions = ['.pdf', '.jpg', '.jpeg', '.png', '.tiff']
    target_files = [f for f in files if f.suffix.lower() in supported_extensions]
    print(f"Found {len(target_files)} supported files to process.")
    
    detailed_reports = []
    processed_count = 0
    failed_count = 0
    
    # Process each supported file
    for idx, file_path in enumerate(target_files, 1):
        print(f"\n--- File {idx}/{len(target_files)} ---")
        
        # Check if there is a corresponding Excel file
        excel_twins = []
        for ext in ['.xls', '.xlsx']:
            twin = inbox_dir / f"{file_path.stem}{ext}"
            if twin.exists():
                excel_twins.append(twin)
                
        # Wait a small delay before processing (except first file) to avoid rate limits
        if idx > 1:
            print("Sleeping 10 seconds between files to avoid rate limit...")
            time.sleep(10)
            
        # Process the file
        response, success = process_file_with_retry(file_path)
        
        if success:
            processed_count += 1
            # Move the file and its Excel twins to the archive
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # Archive original file
            archive_name_orig = f"{file_path.stem}_{timestamp}{file_path.suffix}"
            shutil.move(str(file_path), str(archive_dir / archive_name_orig))
            print(f"Archived file as: {archive_name_orig}")
            
            # Archive Excel twins
            for twin in excel_twins:
                archive_name_twin = f"{twin.stem}_{timestamp}{twin.suffix}"
                shutil.move(str(twin), str(archive_dir / archive_name_twin))
                print(f"Archived Twin Excel as: {archive_name_twin}")
                
            detailed_reports.append(f"📁 **קובץ מעובד: {file_path.name}**\n{response}\n")
        else:
            failed_count += 1
            detailed_reports.append(f"❌ **נכשל עיבוד הקובץ: {file_path.name}**\n{response}\n")
            
    # Move any remaining Excel files or other files that were not processed
    remaining_files = list(inbox_dir.iterdir())
    if remaining_files:
        print("\n--- Archiving remaining files in Inbox ---")
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        for f in remaining_files:
            if f.is_file() and not f.name.startswith('.'):
                archive_name = f"{f.stem}_{timestamp}{f.suffix}"
                shutil.move(str(f), str(archive_dir / archive_name))
                print(f"Archived leftover file: {f.name} -> {archive_name}")
                
    # 2. Get periodic report
    print("\nGenerating final periodic report...")
    weekly_report = cfo.get_periodic_report()
    
    # 3. Formulate Telegram message
    message = f"✅ **סריקת תיקיית הקליטה הושלמה!**\n"
    message += f"עובדו בהצלחה {processed_count} קבצים ותמונות.\n"
    if failed_count > 0:
        message += f"נכשלו {failed_count} קבצים.\n"
    message += f"כל הקבצים הועברו לארכיון.\n\n"
    
    message += "📋 **סיכום מצב פיננסי מעודכן:**\n"
    message += weekly_report
    
    # 4. Send Telegram message
    await send_telegram_message(message)
    print("\n=== Processing Complete ===")

if __name__ == "__main__":
    asyncio.run(main())
