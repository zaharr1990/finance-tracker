import http.server
import socketserver
import json
import os
import datetime
import calendar
from pathlib import Path

# Import agents for live calculations
from agents.market_data import get_market_rates
from agents.debt_strategist import DebtStrategistAgent
from agents.optimization_agent import OptimizationAgent

PORT = 8050
BASE_DIR = Path(__file__).resolve().parent

class DashboardRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def do_GET(self):
        if self.path == '/api/data':
            # Send API response
            self.send_response(200)
            self.send_header('Content-type', 'application/json; charset=utf-8')
            # Enable CORS
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            
            # Load all financial data
            try:
                master_status = self.load_json('data/Master_Financial_Status.json', {
                    "user_name": "זכר",
                    "income": {"fixed": 0, "variable": 0},
                    "fixed_expenses": {"rent_mortgage": 0, "bills": 0, "insurance": 0, "other": 0},
                    "debts": [],
                    "current_balance": 0.0,
                    "last_mentor_message": "אין תובנות מנטור כרגע. העלה צילום מסך או דיווח חדש כדי לקבל פידבק!",
                    "last_periodic_report": ""
                })
                
                history = self.load_json('data/Transaction_History.json', [])
                rules = self.load_json('data/Financial_Goals_Rules.json', {
                    "budget_method": "50/30/20",
                    "weekly_savings_goal": 0,
                    "monthly_savings_goal": 0,
                    "category_limits": {"food": 1000, "transportation": 350, "leisure": 150, "shopping": 200, "other": 400},
                    "alert_thresholds": {"category_percent_warning": 80.0, "category_percent_critical": 100.0}
                })
                
                gamification = self.load_json('data/Gamification.json', {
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
                
                # Fetch live market data
                market_data = get_market_rates()
                
                # Execute live debt restructuring analysis
                debt_strategist = DebtStrategistAgent()
                debt_analysis = debt_strategist.analyze_debts()
                
                # Execute live spending optimization and alert generation
                opt_agent = OptimizationAgent()
                opt_results = opt_agent.analyze_spending()
                
                # Calculate category spent totals for current month
                category_spent = {
                    "food": 0.0,
                    "transportation": 0.0,
                    "leisure": 0.0,
                    "shopping": 0.0,
                    "fixed": 0.0,
                    "debts": 0.0,
                    "other": 0.0
                }
                
                # Get current month dates to calculate burn rate and totals
                today = datetime.date.today()
                first_of_month = datetime.date(today.year, today.month, 1)
                
                monthly_expenses = 0.0
                monthly_income = 0.0
                luxury_expenses = 0.0
                
                for tx in history:
                    date_str = tx.get("date", "")
                    try:
                        tx_date = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
                    except Exception:
                        tx_date = today
                        
                    # Accumulate within current month
                    if tx_date >= first_of_month:
                        amount = tx.get("amount", 0.0)
                        category = tx.get("category", "other")
                        is_income = tx.get("is_income", False)
                        
                        if is_income:
                            monthly_income += amount
                        else:
                            # Avoid double-counting general credit card billing debits in totals,
                            # since individual credit card transactions are already parsed and accumulated.
                            desc_lower = tx.get("description", "").lower()
                            is_cc_payment = any(kw in desc_lower for kw in ["ישראכרט", "מסטרקארד", "כרטיסי אשראי", "חיוב כרטיס", "הורדת כרטיס", "max", "מקס", "כאל", "cal"])
                            if is_cc_payment:
                                continue
                                
                            monthly_expenses += amount
                            if category in category_spent:
                                category_spent[category] += amount
                            else:
                                category_spent["other"] += amount
                                
                            if category in ["shopping", "leisure"]:
                                luxury_expenses += amount

                # Calculate days in month and elapsed days for Burn Rate
                elapsed_days = today.day
                elapsed_days = max(1, elapsed_days)
                burn_rate = monthly_expenses / elapsed_days
                
                # Days remaining in month
                _, total_days = calendar.monthrange(today.year, today.month)
                remaining_days = total_days - elapsed_days
                
                # Project end of month balance
                current_balance = master_status.get("current_balance", 0.0)
                projected_balance = current_balance - (burn_rate * remaining_days)
                
                # Luxury Index: luxury spent as % of total expenses
                luxury_index = (luxury_expenses / monthly_expenses * 100.0) if monthly_expenses > 0 else 0.0
                
                response_data = {
                    "master_status": master_status,
                    "rules": rules,
                    "history": history,
                    "category_spent": category_spent,
                    "market_data": market_data,
                    "gamification": gamification,
                    "debt_analysis": debt_analysis,
                    "predictions": opt_results.get("predictions", []),
                    "active_deals": opt_results.get("active_deals", []),
                    "dashboard_alerts": opt_results.get("dashboard_alerts", []),
                    "metrics": {
                        "monthly_expenses": monthly_expenses,
                        "monthly_income": monthly_income,
                        "burn_rate": burn_rate,
                        "luxury_index": luxury_index,
                        "projected_balance": projected_balance,
                        "elapsed_days": elapsed_days,
                        "remaining_days": remaining_days,
                        "total_days_in_month": total_days
                    }
                }
                
                self.wfile.write(json.dumps(response_data, ensure_ascii=False).encode('utf-8'))
            except Exception as e:
                import traceback
                print(f"Error serving API: {e}")
                traceback.print_exc()
                self.wfile.write(json.dumps({"error": str(e)}).encode('utf-8'))
        else:
            # Fallback to serving index.html if pointing to root /
            if self.path == '/' or self.path == '':
                self.path = '/index.html'
            return super().do_GET()
            
    def load_json(self, relative_path, default):
        p = BASE_DIR / relative_path
        if not p.exists():
            return default
        try:
            with open(p, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return default

def start_server():
    class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True

    server_address = ('', PORT)
    httpd = ThreadingHTTPServer(server_address, DashboardRequestHandler)
    print(f"Server started at http://localhost:{PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Stopping server...")
        httpd.server_close()

if __name__ == '__main__':
    start_server()
