import datetime
import json
import config

class FeedbackTrackerAgent:
    def __init__(self):
        pass
        
    def evaluate_performance(self) -> dict:
        """Evaluates user and agent performance, and auto-optimizes settings/keywords."""
        history = config.load_transaction_history()
        rules = config.load_goals_rules()
        categories_map = config.load_categories_map()
        feedback_log = config.load_feedback_log()
        
        # 1. Evaluate User Adherence
        limits = rules.get("category_limits", {})
        totals = {cat: 0.0 for cat in limits.keys()}
        totals["other"] = 0.0
        
        # Look at last 7 days for weekly review
        today = datetime.date.today()
        seven_days_ago = today - datetime.timedelta(days=7)
        
        weekly_tx_count = 0
        unclassified_count = 0
        new_keywords_added = {}
        
        for tx in history:
            tx_date_str = tx.get("date", "")
            try:
                tx_date = datetime.date.fromisoformat(tx_date_str)
            except ValueError:
                continue
                
            if tx_date >= seven_days_ago:
                weekly_tx_count += 1
                cat = tx.get("category", "other")
                if cat == "other":
                    unclassified_count += 1
                    
                if not tx.get("is_income", False):
                    if cat not in totals:
                        totals[cat] = 0.0
                    totals[cat] += tx.get("amount", 0.0)
                    
                # Learning/Optimization: Auto-add keywords to Category Map if confidence is high
                # If a merchant/description is parsed into a category, check if it's in categories_map.
                desc = tx.get("description", "").strip()
                confidence = tx.get("confidence", 0.0)
                
                if desc and confidence > 0.8 and cat in categories_map and cat != "other":
                    # Check if keyword already exists in any category
                    already_exists = False
                    for existing_cat, kw_list in categories_map.items():
                        if any(kw.lower() in desc.lower() for kw in kw_list):
                            already_exists = True
                            break
                            
                    if not already_exists:
                        # Add the merchant description as a new keyword
                        categories_map[cat].append(desc)
                        if cat not in new_keywords_added:
                            new_keywords_added[cat] = []
                        new_keywords_added[cat].append(desc)
                        
        # Save categories map if changed
        if new_keywords_added:
            config.save_categories_map(categories_map)
            
        # Calculate budget compliance score
        overspent_categories = []
        adherence_score = 100.0
        for cat, limit in limits.items():
            spent = totals.get(cat, 0.0)
            if limit > 0 and spent > limit:
                overspent = spent - limit
                overspent_categories.append((cat, overspent))
                # Reduce score based on percentage overspent
                adherence_score -= min(25.0, (overspent / limit) * 25.0)
                
        adherence_score = max(0.0, adherence_score)
        
        # 2. Build Feedback Report
        report_lines = [
            f"### 📈 דוח מעקב ביצועים שבועי - {today.strftime('%d/%m/%Y')}",
            f"- **מספר הוצאות שנרשמו השבוע:** {weekly_tx_count}",
            f"- **ציון עמידה בתקציב (Adherence Score):** {adherence_score:.1f}/100"
        ]
        
        if overspent_categories:
            report_lines.append("\n**⚠️ קטגוריות שחרגו השבוע:**")
            for cat, amt in overspent_categories:
                report_lines.append(f"- **{self._translate_cat(cat)}**: חריגה של ₪{amt:,.2f}")
        else:
            report_lines.append("\n**🎉 מעולה! עמדת בכל יעדי התקציב שלך השבוע.**")
            
        if unclassified_count > 0:
            report_lines.append(f"- *הערה:* {unclassified_count} הוצאות סווגו כ'שונות'. מומלץ לפרט יותר בהודעות כדי שאוכל לקטלג נכון.")
            
        if new_keywords_added:
            report_lines.append("\n**🤖 אופטימיזציה עצמית של הסוכנים (למידת מכונה מקומית):**")
            for cat, keywords in new_keywords_added.items():
                kws_str = ", ".join([f"'{k}'" for k in keywords])
                report_lines.append(f"- הוספתי את מילות המפתח {kws_str} לקטגוריית **{self._translate_cat(cat)}** לשיפור הזיהוי האוטומטי הבא.")
                
        # 3. Log the feedback
        review_entry = {
            "date": today.isoformat(),
            "weekly_tx_count": weekly_tx_count,
            "adherence_score": adherence_score,
            "overspent_categories": overspent_categories,
            "new_keywords_added": new_keywords_added
        }
        feedback_log["weekly_reviews"].append(review_entry)
        
        # Limit feedback logs size
        if len(feedback_log["weekly_reviews"]) > 52:
            feedback_log["weekly_reviews"] = feedback_log["weekly_reviews"][-52:]
            
        config.save_feedback_log(feedback_log)
        
        return {
            "adherence_score": adherence_score,
            "weekly_tx_count": weekly_tx_count,
            "new_keywords_added": new_keywords_added,
            "message": "\n".join(report_lines)
        }
        
    def _translate_cat(self, cat: str) -> str:
        translations = {
            "food": "מזון ומסעדות",
            "transportation": "תחבורה ורכב",
            "leisure": "פנאי ובידור",
            "shopping": "קניות וסגנון חיים",
            "fixed": "הוצאות קבועות וחשבונות",
            "debts": "חובות והלוואות",
            "other": "שונות"
        }
        return translations.get(cat, cat)
