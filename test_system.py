import os
import json
import datetime
import shutil
import config
from agents.cfo_agent import CFOAgent

def print_banner(title):
    print("=" * 60)
    print(f" {title} ".center(60, "="))
    print("=" * 60)

def main():
    print_banner("הרצת סימולטור בדיקות למחלקה הפיננסית (CFO Assistant)")
    
    # 1. Back up existing data to avoid overriding real data
    backup_dir = config.DATA_DIR / "backup_test"
    backup_dir.mkdir(exist_ok=True)
    for p in [config.MASTER_STATUS_PATH, config.GOALS_RULES_PATH, config.CATEGORIES_MAP_PATH, config.TRANSACTION_HISTORY_PATH, config.FEEDBACK_LOG_PATH]:
        if p.exists():
            shutil.copy(p, backup_dir / p.name)
            
    try:
        # Reset files to clean states for test
        print("אתחול קבצי בדיקה...")
        
        test_status = {
            "user_name": "זכר (בדיקה)",
            "income": {"fixed": 12000, "variable": 0},
            "fixed_expenses": {"rent_mortgage": 4000, "bills": 1000, "insurance": 500, "other": 0},
            "debts": [
                {"name": "הלוואה לרכב", "amount": 25000, "monthly_payment": 1200, "interest_rate": 4.5}
            ],
            "current_balance": 5000.0  # starting balance
        }
        config.save_master_status(test_status)
        
        test_rules = {
            "budget_method": "50/30/20",
            "weekly_savings_goal": 500,
            "monthly_savings_goal": 2000,
            "category_limits": {
                "food": 1500,
                "transportation": 800,
                "leisure": 1000,
                "shopping": 1000,
                "other": 500
            },
            "alert_thresholds": {
                "category_percent_warning": 80.0,
                "category_percent_critical": 100.0
            }
        }
        config.save_goals_rules(test_rules)
        
        test_map = {
            "food": ["שופרסל", "רמי לוי", "וולט"],
            "transportation": ["פז", "סונול", "דור אלון"],
            "leisure": ["נטפליקס", "ספוטיפיי"],
            "shopping": ["זארה", "עדיקה"],
            "fixed": ["שכירות", "חשמל"],
            "debts": ["הלוואה"]
        }
        config.save_categories_map(test_map)
        
        # Clear transaction history
        config.save_transaction_history([])
        
        # Clear feedback logs
        config.save_feedback_log({"weekly_reviews": [], "agent_optimizations": []})
        
        # Initialize CFO Agent
        cfo = CFOAgent()
        
        # Test Case 1: Parse a text transaction
        print("\n[בדיקה 1] רישום הוצאה ראשונה בטקסט (שופרסל)...")
        response1 = cfo.process_input(text="הוצאתי 250 שקלים על קניות בשופרסל")
        print("\nתגובת ה-CFO:")
        print(response1)
        
        # Test Case 2: Parse a text transaction with a new merchant (self-learning test)
        # We will check if the keyword gets auto-learned
        print("\n[בדיקה 2] רישום הוצאה עם בית עסק חדש (סיווג אוטומטי ולמידה)...")
        # Simulate a parse with high confidence for a new merchant name
        # If Gemini is configured, it will run. If not, it will run fallback.
        # Let's test a transaction text that will parse to food: "שילמתי 180 שקלים בוולט"
        response2 = cfo.process_input(text="הוצאתי 180 שקלים בוולט")
        print("\nתגובת ה-CFO:")
        print(response2)
        
        # Verify if categories map was updated with any new keywords or if transaction list has items
        history = config.load_transaction_history()
        print(f"\nהיסטוריית תנועות מכילה כרגע {len(history)} פריטים.")
        for idx, tx in enumerate(history, 1):
            print(f" {idx}. {tx['date']} | {tx['description']} | ₪{tx['amount']} | קטגוריה: {tx['category']}")
            
        status = config.load_master_status()
        print(f"יתרה מעודכנת בחשבון הבדיקה: ₪{status['current_balance']:,.2f}")
        
        # Test Case 3: Get Periodic Report
        print_banner("הרצת דוח תקופתי (CFO Periodic Report)")
        report = cfo.get_periodic_report()
        print(report)
        
        # Test Case 4: Verify auto-learning output in Categories Map
        updated_map = config.load_categories_map()
        print("\n[בדיקה 4] בדיקת מפת מילות המפתח המעודכנת (למידה עצמית):")
        print(json.dumps(updated_map, ensure_ascii=False, indent=2))
        
        print("\n" + "="*50)
        print("הבדיקות הסתיימו בהצלחה!")
        print("="*50)
        
    finally:
        # Restore backup
        print("\nשחזור נתוני המשתמש המקוריים...")
        for p in [config.MASTER_STATUS_PATH, config.GOALS_RULES_PATH, config.CATEGORIES_MAP_PATH, config.TRANSACTION_HISTORY_PATH, config.FEEDBACK_LOG_PATH]:
            backup_file = backup_dir / p.name
            if backup_file.exists():
                shutil.copy(backup_file, p)
        # Delete backup folder
        shutil.rmtree(backup_dir)
        print("הנתונים המקוריים שוחזרו בהצלחה.")

if __name__ == "__main__":
    main()
