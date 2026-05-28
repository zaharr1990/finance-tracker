import os
import datetime
import config
from agents.budget_analyst import BudgetAnalystAgent
from agents.debt_strategist import DebtStrategistAgent
from agents.optimization_agent import OptimizationAgent
from agents.mentor_agent import MentorAgent
from agents.feedback_tracker_agent import FeedbackTrackerAgent

class CFOAgent:
    def __init__(self):
        self.analyst = BudgetAnalystAgent()
        self.debt_strategist = DebtStrategistAgent()
        self.optimizer = OptimizationAgent()
        self.mentor = MentorAgent()
        self.tracker = FeedbackTrackerAgent()
        
    def process_input(self, text: str = None, image_path: str = None, document_path: str = None) -> str:
        """Processes transaction (text, screenshot, or document/PDF) and returns a complete dashboard reply."""
        # 1. Parse input
        if document_path:
            parsed_res = self.analyst.parse_document(document_path)
        elif image_path:
            parsed_res = self.analyst.parse_image(image_path)
        elif text:
            parsed_res = self.analyst.parse_text(text)
        else:
            return "משהו השתבש, לא התקבל קלט לניתוח."
            
        # Extract fields from normalized dict
        transactions = parsed_res.get("transactions", [])
        extracted_current_balance = parsed_res.get("extracted_current_balance")
        extracted_debts = parsed_res.get("extracted_debts", [])
        extracted_fees = parsed_res.get("extracted_fees", [])
        
        # 2. Process extracted debts/loans
        loans_updated_msg = ""
        if extracted_debts:
            status = config.load_master_status()
            current_debts = status.get("debts", [])
            updated_names = []
            
            for ed in extracted_debts:
                # Look for existing debt with similar name
                found = False
                for cd in current_debts:
                    if ed["name"].lower() in cd.get("name", "").lower() or cd.get("name", "").lower() in ed["name"].lower():
                        cd["amount"] = ed["amount"]
                        if "monthly_payment" in ed:
                            cd["monthly_payment"] = ed["monthly_payment"]
                        if "interest_rate" in ed:
                            cd["interest_rate"] = ed["interest_rate"]
                        if "interest_type" in ed:
                            cd["interest_type"] = ed["interest_type"]
                        if "is_linked_to_cpi" in ed:
                            cd["is_linked_to_cpi"] = ed["is_linked_to_cpi"]
                        found = True
                        updated_names.append(cd["name"])
                        break
                if not found:
                    current_debts.append({
                        "name": ed["name"],
                        "amount": ed["amount"],
                        "monthly_payment": ed.get("monthly_payment", ed["amount"] / 12.0),
                        "interest_rate": ed.get("interest_rate", 5.0),
                        "interest_type": ed.get("interest_type", "fixed"),
                        "is_linked_to_cpi": ed.get("is_linked_to_cpi", False)
                    })
                    updated_names.append(ed["name"])
                    
            status["debts"] = current_debts
            config.save_master_status(status)
            loans_updated_msg = f"🛡️ **עודכנו פרטי הלוואות/חובות במערכת:** {', '.join(updated_names)}\n"

        # 3. Inject extracted banking fees as transactions
        fees_added_msg = ""
        if extracted_fees:
            fees_details = []
            for fee in extracted_fees:
                tx_fee = {
                    "amount": fee["amount"],
                    "category": "other",
                    "description": f"עמלה/דמי כרטיס: {fee['description']}",
                    "is_income": False,
                    "date": datetime.date.today().isoformat(),
                    "confidence": 0.95
                }
                transactions.append(tx_fee)
                fees_details.append(f"₪{fee['amount']:.2f} ({fee['description']})")
            fees_added_msg = f"💸 **זוהו עמלות בנק ודמי כרטיס:** {', '.join(fees_details)}\n"

        # Filter out empty or zero transactions
        valid_txs = [tx for tx in transactions if tx.get("amount", 0.0) > 0]
        
        # Proceed if any transaction/balance/debt was extracted
        if not valid_txs and extracted_current_balance is None and not extracted_debts:
            return "לא הצלחתי לזהות תנועות פיננסיות, יתרה תקינה או פרטי חוב בקלט שסיפקת. אנא ודא שהנתונים ברורים."
            
        # 4. Save transactions and update master balance
        updated_status = self.analyst.apply_transactions(valid_txs, extracted_current_balance=extracted_current_balance)
        new_balance = updated_status.get("current_balance", 0.0)
        
        # 5. Run feedback tracker for local auto-learning (updates keywords map)
        tracker_res = self.tracker.evaluate_performance()
        adherence_score = tracker_res.get("adherence_score", 100.0)
        
        # 6. Check Gamification Achievements & Level Up
        new_achievements = self._update_gamification(new_balance, valid_txs)
        
        # 7. Check for optimizations and budget limits
        opt_results = self.optimizer.analyze_spending()
        warnings = opt_results.get("warnings", [])
        
        # 8. Generate Mentor message (empowered with behavioral insights, score, and achievements)
        history = config.load_transaction_history()
        insights = self.mentor.get_behavioral_insights(history)
        mentor_context = valid_txs[0] if valid_txs else {"amount": 0.0, "description": "עדכון יתרה ישיר"}
        
        mentor_msg = self.mentor.generate_feedback(
            recent_transaction=mentor_context,
            current_balance=new_balance,
            adherence_score=adherence_score,
            behavioral_insights=insights,
            new_achievements=new_achievements
        )
        
        # Save last mentor message to master status
        status = config.load_master_status()
        status["last_mentor_message"] = mentor_msg
        config.save_master_status(status)
        
        # 9. Format the reply
        response = ""
        if valid_txs:
            tx_details = []
            for tx in valid_txs:
                amount = tx.get("amount", 0.0)
                category = tx.get("category", "other")
                desc = tx.get("description", "תנועה כללית")
                is_income = tx.get("is_income", False)
                
                type_icon = "📈" if is_income else "💸"
                cat_translated = self.optimizer._translate_cat(category)
                tx_details.append(f"- {type_icon} **{desc}**: ₪{amount:,.2f} ({cat_translated})")
                
            tx_details_str = "\n".join(tx_details)
            response += f"### 📊 נקלטו {len(valid_txs)} תנועות חדשות במערכת!\n\n{tx_details_str}\n\n"
        else:
            response += "### 📊 הסטטוס הפיננסי עודכן!\n\n"
            
        if extracted_current_balance is not None:
            response += f"🔍 **יתרת עובר ושב עודכנה ישירות מהמסמך/צילום המסך:** ₪{new_balance:,.2f}\n"
        else:
            response += f"💰 **יתרת עובר ושב מעודכנת:** ₪{new_balance:,.2f}\n"
            
        response += "\n"
        if loans_updated_msg:
            response += loans_updated_msg
        if fees_added_msg:
            response += fees_added_msg
            
        if new_achievements:
            ach_unlocked_str = " | ".join(new_achievements)
            response += f"🏆 **הישגים חדשים שנפתחו:** {ach_unlocked_str}\n"
            
        if warnings:
            response += f"\n🚨 **התראות תקציב:**\n" + "\n".join(warnings) + "\n"
            
        response += f"\n🎓 **מנטור פיננסי:**\n{mentor_msg}"
        
        return response.strip()

    def _update_gamification(self, current_balance: float, valid_txs: list) -> list:
        """Helper to compute XP points, level up, and achievements."""
        gam = config.load_gamification()
        status = config.load_master_status()
        
        # Award XP for transactions logged
        xp_earned = len(valid_txs) * 10
        gam["xp"] += xp_earned
        
        new_achievements = []
        
        # Achievement 1: overdraft_broken (balance > 0)
        ach_overdraft = gam["achievements"]["overdraft_broken"]
        if current_balance > 0 and not ach_overdraft["unlocked"]:
            ach_overdraft["unlocked"] = True
            gam["xp"] += 50
            new_achievements.append(ach_overdraft["name"])
            
        # Achievement 2: persistent_tracker (total history count >= 15)
        ach_tracker = gam["achievements"]["persistent_tracker"]
        history = config.load_transaction_history()
        if len(history) >= 15 and not ach_tracker["unlocked"]:
            ach_tracker["unlocked"] = True
            gam["xp"] += 50
            new_achievements.append(ach_tracker["name"])
            
        # Track max historical debt and check debt reduction
        debts = status.get("debts", [])
        current_debt_sum = sum(d.get("amount", 0.0) for d in debts)
        
        if current_debt_sum > gam.get("max_historical_debt", 0.0):
            gam["max_historical_debt"] = current_debt_sum
            
        # Achievement 3: debt_warrior_25 (debt reduced by 25% compared to historical maximum)
        ach_debt_25 = gam["achievements"]["debt_warrior_25"]
        if gam.get("max_historical_debt", 0.0) > 1000.0 and current_debt_sum <= gam["max_historical_debt"] * 0.75:
            if not ach_debt_25["unlocked"]:
                ach_debt_25["unlocked"] = True
                gam["xp"] += 150
                new_achievements.append(ach_debt_25["name"])
                
        # Achievement 4: first_debt_paid
        ach_first_paid = gam["achievements"]["first_debt_paid"]
        # If user had debt historically, and now has 0
        if gam.get("max_historical_debt", 0.0) > 0.0 and current_debt_sum == 0.0:
            if not ach_first_paid["unlocked"]:
                ach_first_paid["unlocked"] = True
                gam["xp"] += 100
                new_achievements.append(ach_first_paid["name"])
                
        # Achievement 5: budget_master (unlocked if adherence score is 100 on weekly evaluation)
        ach_budget = gam["achievements"]["budget_master"]
        # Let's say if we check historical reviews and last score was 100
        logs = config.load_feedback_log()
        reviews = logs.get("weekly_reviews", [])
        if reviews and reviews[-1].get("adherence_score", 0.0) == 100.0 and not ach_budget["unlocked"]:
            ach_budget["unlocked"] = True
            gam["xp"] += 100
            new_achievements.append(ach_budget["name"])
            
        # Calculate level: 300 XP per level
        new_level = (gam["xp"] // 300) + 1
        if new_level > gam["level"]:
            gam["level"] = new_level
            # Also notify level up
            new_achievements.append(f"עליית רמה! רמה {new_level} 🌟")
            
        config.save_gamification(gam)
        return new_achievements

    def get_periodic_report(self) -> str:
        """Generates the weekend report detailing full status, debts, budget rules, predictions and feedback."""
        status = config.load_master_status()
        rules = config.load_goals_rules()
        gam = config.load_gamification()
        
        # Get spending analysis
        opt_results = self.optimizer.analyze_spending()
        category_totals = opt_results.get("category_totals", {})
        limits = rules.get("category_limits", {})
        predictions = opt_results.get("predictions", [])
        deals = opt_results.get("active_deals", [])
        
        # Get debt report
        debt_results = self.debt_strategist.analyze_debts()
        debt_msg = debt_results.get("message", "")
        
        # Get tracker feedback (runs weekly analysis)
        tracker_results = self.tracker.evaluate_performance()
        tracker_msg = tracker_results.get("message", "")
        
        # Format the detailed status update
        total_spent = sum(v for k, v in category_totals.items() if k != "income")
        current_balance = status.get("current_balance", 0.0)
        
        categories_details = []
        for cat, limit in limits.items():
            spent = category_totals.get(cat, 0.0)
            percent = (spent / limit * 100.0) if limit > 0 else 0.0
            categories_details.append(f"- **{self.optimizer._translate_cat(cat)}**: נוצל ₪{spent:,.2f} מתוך ₪{limit:,.2f} ({percent:.1f}%)")
            
        # Forecast section
        forecast_details = ""
        if predictions:
            lines = [f"- {p['title']}: {p['message']}" for p in predictions]
            forecast_details = "\n### 📅 חיזוי עונתי והכנות תקציביות קדימה:\n" + "\n".join(lines) + "\n\n---"
            
        # Cost savings section
        savings_details = ""
        if deals:
            lines = [f"- חסוך ₪{d['monthly_savings']:.2f}/חודש על {d['service_name']} (מעבר ל{d['provider']})" for d in deals]
            savings_details = "\n### 💡 ציד כספים אקטיבי (הצעות חיסכון בשוק):\n" + "\n".join(lines) + "\n\n---"
            
        report = f"""
## 📊 דוח סטטוס פיננסי תקופתי - {status.get('user_name', 'משתמש')}

💰 **יתרת עובר ושב נוכחית:** ₪{current_balance:,.2f}
📉 **סך הוצאות החודש הנוכחי:** ₪{total_spent:,.2f}
🌟 **רמת גיימיפיקציה:** רמה {gam.get('level', 1)} ({gam.get('xp', 0)} XP)

### 🍕 פירוט הוצאות לפי קטגוריות:
{chr(10).join(categories_details)}

---
{forecast_details}
{savings_details}

{tracker_msg}

---

### 🛡️ מצב חובות והלוואות (כולל הדמיות החזר):
{debt_msg}

---

💡 *המחלקה הפיננסית מנטרת את החשבון שלך 24/7. שלח צילום מסך או דיווח טקסטואלי בכל זמן.*
"""
        # Save last report to master status
        status = config.load_master_status()
        status["last_periodic_report"] = report.strip()
        config.save_master_status(status)
        
        return report.strip()
