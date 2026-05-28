import google.generativeai as genai
import config
import random
import datetime

class MentorAgent:
    def __init__(self):
        self.model_name = "gemini-2.5-flash-lite"
        
    def generate_feedback(self, 
                          recent_transaction: dict = None, 
                          current_balance: float = 0.0, 
                          adherence_score: float = 100.0,
                          behavioral_insights: dict = None,
                          new_achievements: list = None) -> str:
        """
        Generates encouraging, behavioral finance advice in Hebrew.
        Incorporates gamification achievements, jargon-free explanations, and spending habits.
        """
        if not config.GEMINI_API_KEY:
            return self._get_fallback_message(recent_transaction, current_balance, new_achievements)
            
        system_prompt = """
You are a warm, highly empathetic, and professional Financial Coach & Mental Mentor.
Your goal is to reduce the user's financial stress, explain behavioral finance habits (like delaying gratification, avoiding emotional shopping, compound interest, emergency funds), and keep them motivated.
Address the user as "זכר" (the user's name).
Keep the response relatively short (2-4 sentences maximum) for a Telegram message, and write strictly in friendly, supportive Hebrew. Do not lecture or sound judgmental. Be extremely encouraging!

If the user has unlocked new achievements (e.g. "שברנו את תקרת המינוס!"), congratulate them warmly with emojis.
If the user has a behavioral weakness (e.g. weekend spending spike), gently mention it and suggest a micro-habit (like the 24-hour rule or weekend cash limit) without making them feel bad.
If they ask or need clarification on complex terms (like Prime rate, indexation/הצמדה, BDI), simplify it into one easy-to-understand sentence.
"""
        
        # Build context string
        context_parts = []
        if recent_transaction:
            context_parts.append(f"Recent Transaction: {recent_transaction}.")
        context_parts.append(f"Current Account Balance: ₪{current_balance:,.2f}.")
        context_parts.append(f"Weekly Budget Adherence Score: {adherence_score:.1f}/100.")
        
        if behavioral_insights:
            context_parts.append(f"Behavioral Insights: {behavioral_insights}.")
            
        if new_achievements:
            context_parts.append(f"New Unlocked Achievements: {', '.join(new_achievements)}.")
            
        user_context = "\n".join(context_parts)
        
        try:
            model = genai.GenerativeModel(self.model_name, system_instruction=system_prompt)
            response = model.generate_content(user_context)
            return response.text.strip()
        except Exception as e:
            print(f"Error in MentorAgent Gemini call: {e}")
            return self._get_fallback_message(recent_transaction, current_balance, new_achievements)

    def _get_fallback_message(self, recent_transaction, current_balance, new_achievements) -> str:
        if new_achievements:
            ach_str = " | ".join(new_achievements)
            return f"כל הכבוד זכר! 🎉 הגעת להישג מדהים במערכת: **{ach_str}**. צעד נוסף לעבר העצמאות הכלכלית שלך!"
            
        if current_balance < 0:
            return "זכר, המינוס הוא לא גזירת גורל אלא זמני בלבד. יחד אנחנו מנתחים את התמונה, מייעלים הוצאות קבועות ונשבור את תקרת המינוס. תמשיך לתעד, כל רישום נותן לך כוח!"
            
        quotes = [
            "כל רישום קטן מקרב אותך לשליטה מלאה בכסף שלך, זכר. המשך כך!",
            "ניהול תקציב הוא לא על הגבלות, אלא על חופש ובחירה מודעת במטרות שבאמת חשובות לך.",
            "צעד אחר צעד, חסכון קטן היום בונה שקט נפשי וביטחון כלכלי למחר.",
            "כל הכבוד על ההתמדה ברישום ההוצאות! מודעות היא חצי הדרך להצלחה."
        ]
        return random.choice(quotes)

    def get_behavioral_insights(self, history: list) -> dict:
        """
        Analyzes transaction history to find behavioral trends:
        - Weekend spend ratio
        - Late night/emotional shopping indicators
        - High frequency merchant warnings
        """
        if not history:
            return {
                "weekend_spend_ratio": 0.0,
                "emotional_shopping_flag": False,
                "warnings": []
            }
            
        weekend_spend = 0.0
        total_leisure_shopping = 0.0
        late_night_tx_count = 0
        
        for tx in history:
            if tx.get("is_income", False):
                continue
            
            cat = tx.get("category", "other")
            amount = tx.get("amount", 0.0)
            date_str = tx.get("date", "")
            
            # Check weekend (Thursday/Friday/Saturday in Israel represent weekend spend cycles)
            try:
                dt = datetime.date.fromisoformat(date_str)
                # weekday() in python: 0 = Monday, ..., 3 = Thursday, 4 = Friday, 5 = Saturday, 6 = Sunday
                if dt.weekday() in [3, 4, 5]: # Thu, Fri, Sat
                    if cat in ["leisure", "shopping", "food"]:
                        weekend_spend += amount
                if cat in ["leisure", "shopping"]:
                    total_leisure_shopping += amount
            except ValueError:
                pass
                
            # Check late night transactions if timestamp is available
            ts_str = tx.get("timestamp", "")
            if ts_str and "T" in ts_str:
                try:
                    time_part = ts_str.split("T")[1]
                    hour = int(time_part.split(":")[0])
                    if hour >= 23 or hour <= 4:
                        if cat in ["shopping", "leisure"]:
                            late_night_tx_count += 1
                except Exception:
                    pass
                    
        weekend_ratio = (weekend_spend / total_leisure_shopping * 100) if total_leisure_shopping > 0 else 0.0
        
        warnings = []
        if weekend_ratio > 60.0:
            warnings.append("זיהינו שמעל 60% מהוצאות הפנאי והקניות שלך מתרכזות בסופי השבוע. מומלץ לקבוע תקציב סופ\"ש מוגדר במזומן.")
            
        if late_night_tx_count >= 3:
            warnings.append("רשמת מספר קניות בשעות הלילה המאוחרות. שים לב אם מדובר בקניות רגשיות, ונסה להחיל את חוק ה-24 שעות.")
            
        return {
            "weekend_spend_ratio": weekend_ratio,
            "emotional_shopping_flag": late_night_tx_count >= 3,
            "warnings": warnings
        }
