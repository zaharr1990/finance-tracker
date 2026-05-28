import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Find directory of current script
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables
load_dotenv(BASE_DIR / ".env")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Data directories
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

MASTER_STATUS_PATH = DATA_DIR / "Master_Financial_Status.json"
GOALS_RULES_PATH = DATA_DIR / "Financial_Goals_Rules.json"
CATEGORIES_MAP_PATH = DATA_DIR / "Expense_Categories_Map.json"
TRANSACTION_HISTORY_PATH = DATA_DIR / "Transaction_History.json"
FEEDBACK_LOG_PATH = DATA_DIR / "Performance_Feedback_Log.json"
GAMIFICATION_PATH = DATA_DIR / "Gamification.json"

def _load_json(path, default_factory):
    if not path.exists():
        data = default_factory()
        _save_json(path, data)
        return data
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading {path}: {e}")
        return default_factory()

def _save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving to {path}: {e}")

# Helper functions for loading/saving databases
def load_master_status():
    return _load_json(MASTER_STATUS_PATH, lambda: {
        "user_name": "זכר",
        "income": {"fixed": 0, "variable": 0},
        "fixed_expenses": {"rent_mortgage": 0, "bills": 0, "insurance": 0, "other": 0},
        "debts": [],
        "current_balance": 0
    })

def save_master_status(data):
    _save_json(MASTER_STATUS_PATH, data)

def load_goals_rules():
    return _load_json(GOALS_RULES_PATH, lambda: {
        "budget_method": "50/30/20",
        "weekly_savings_goal": 0,
        "monthly_savings_goal": 0,
        "category_limits": {"food": 1500, "transportation": 800, "leisure": 1000, "shopping": 1000, "other": 500},
        "alert_thresholds": {"category_percent_warning": 80.0, "category_percent_critical": 100.0}
    })

def save_goals_rules(data):
    _save_json(GOALS_RULES_PATH, data)

def load_categories_map():
    return _load_json(CATEGORIES_MAP_PATH, lambda: {
        "food": [], "transportation": [], "leisure": [], "shopping": [], "fixed": [], "debts": []
    })

def save_categories_map(data):
    _save_json(CATEGORIES_MAP_PATH, data)

def load_transaction_history():
    return _load_json(TRANSACTION_HISTORY_PATH, list)

def save_transaction_history(data):
    _save_json(TRANSACTION_HISTORY_PATH, data)

def load_feedback_log():
    return _load_json(FEEDBACK_LOG_PATH, lambda: {"weekly_reviews": [], "agent_optimizations": []})

def save_feedback_log(data):
    _save_json(FEEDBACK_LOG_PATH, data)

def load_gamification():
    return _load_json(GAMIFICATION_PATH, lambda: {
        "xp": 0,
        "level": 1,
        "achievements": {
            "overdraft_broken": {"name": "שברנו את תקרת המינוס! 🎉", "unlocked": False, "description": "יתרת העובר ושב חיובית"},
            "first_debt_paid": {"name": "חיסול החוב הראשון! ⚡", "unlocked": False, "description": "סגרת לפחות הלוואה אחת במערכת"},
            "debt_warrior_25": {"name": "לוחם חובות - 25% 🛡️", "unlocked": False, "description": "פרעת 25% ומעלה מסך החובות שלך"},
            "budget_master": {"name": "שומר הממלכה 🍕", "unlocked": False, "description": "עמידה מלאה בכל יעדי התקציב השבועיים"},
            "persistent_tracker": {"name": "מתעד מתמיד 📅", "unlocked": False, "description": "תיעדת לפחות 15 עסקאות במערכת"}
        },
        "max_historical_debt": 0.0
    })

def save_gamification(data):
    _save_json(GAMIFICATION_PATH, data)
