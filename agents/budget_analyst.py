import json
import datetime
from PIL import Image
import google.generativeai as genai
import config

# Configure the Gemini API
if config.GEMINI_API_KEY:
    genai.configure(api_key=config.GEMINI_API_KEY)

class BudgetAnalystAgent:
    def __init__(self):
        self.model_name = "gemini-2.5-flash-lite"
        
    def _get_prompt(self, categories_map):
        return f"""
You are a financial parsing expert. Parse the user's input (which could be a text transaction report, a PDF bank/credit statement, or a screenshot showing one or more transactions) and extract details of all discrete, individual financial transactions detected. Also check for a displayed current account balance or credit card debt balance, and any loan/debt details or bank fees.

Always respond in JSON format matching this schema:
{{
  "transactions": [
    {{
      "amount": float (absolute value, e.g. 50.0),
      "category": string (must be one of: "food", "transportation", "leisure", "shopping", "fixed", "debts", "other"),
      "description": string (name of business, description of expense/income),
      "is_income": boolean (true if it is money received/salary/credit refund, false if it is an expense/purchase/payment),
      "date": string (YYYY-MM-DD format. Use the current date if not specified. Current date is: {datetime.date.today().isoformat()}),
      "confidence": float (between 0.0 and 1.0 indicating how confident you are in this parsing)
    }}
  ],
  "extracted_current_balance": float or null (extract ONLY if you see a clear current account balance or total credit card debt balance displayed on the page. Otherwise, return null. Respect negative balances/minuses),
  "extracted_debts": [
    {{
      "name": string (name of the loan or debt, e.g. "הלוואה לרכב"),
      "amount": float (total remaining debt principal/balance),
      "monthly_payment": float (monthly payment amount),
      "interest_rate": float (interest rate percentage, e.g. 6.5),
      "interest_type": string (must be one of: "prime", "fixed", "variable", "other"),
      "is_linked_to_cpi": boolean (true if explicitly linked to CPI index, false otherwise)
    }}
  ],
  "extracted_fees": [
    {{
      "description": string (description of the fee/commission, e.g. "עמלת עובר ושב", "דמי כרטיס"),
      "amount": float (absolute value of the fee)
    }}
  ]
}}

Here is the current category mapping rule to help you classify the transactions:
{json.dumps(categories_map, ensure_ascii=False, indent=2)}

CRITICAL RULES:
1. **NO SUMMARY METRICS**: Do NOT extract overall card limits, total monthly spending summary cards (e.g., 'Total May expenses', 'סה"כ חיוב חודשי', 'סה"כ הוצאות'), overview charts, or start/end summary lines as transactions. Doing so causes double-counting. Extract ONLY discrete, individual transaction rows (single purchases, bank transfers, cash deposits).
2. **CATEGORY MATCHING**: If the business name matches any of the keywords in the categories map, classify it accordingly.
3. If it's a fixed bill (rent, electricity, water, internet) classify as "fixed".
4. If it's a debt/loan repayment, classify as "debts".
5. If no categories match, default to "other".
6. Keep descriptions clean, in Hebrew or English depending on the source.
7. Extract ALL individual transactions you can clearly see in the image, text, or document. If there are multiple transactions in a list, return all of them in the "transactions" array.
8. If a balance is clearly visible (e.g. 'עו"ש: ₪-5,000', 'יתרה נוכחית: ₪4,000', 'Current Balance: -5000'), extract it into "extracted_current_balance". Make sure to preserve the minus sign for negative balances.
9. Extract any explicit loan details (debt name, remaining principal, monthly payment, interest rate) if visible.
10. Extract any banking or card fee line-items (commissions, maintenance fees) as "extracted_fees" to help optimize expenses.
"""

    def _normalize_response(self, text_content: str) -> dict:
        """Normalizes the JSON response from Gemini to extract transactions list, current balance, debts, and fees."""
        cleaned_content = text_content.strip()
        if cleaned_content.startswith("```json"):
            cleaned_content = cleaned_content[7:]
        if cleaned_content.startswith("```"):
            cleaned_content = cleaned_content[3:]
        if cleaned_content.endswith("```"):
            cleaned_content = cleaned_content[:-3]
        cleaned_content = cleaned_content.strip()
        
        try:
            parsed = json.loads(cleaned_content)
        except Exception as e:
            # Try to recover if there is extra trailing data like double closing brackets
            try:
                last_brace_idx = cleaned_content.rfind('}')
                if last_brace_idx != -1:
                    trimmed = cleaned_content[:last_brace_idx+1]
                    parsed = json.loads(trimmed)
                else:
                    raise e
            except Exception as e2:
                print(f"Error normalizing JSON response: {e}. Raw content: {text_content}")
                return {
                    "transactions": [],
                    "extracted_current_balance": None,
                    "extracted_debts": [],
                    "extracted_fees": []
                }
                
        try:
            transactions = []
            extracted_current_balance = None
            extracted_debts = []
            extracted_fees = []
            
            if isinstance(parsed, dict):
                # Extract transactions list
                if "transactions" in parsed:
                    tx_list = parsed["transactions"]
                    if isinstance(tx_list, list):
                        transactions = tx_list
                    elif isinstance(tx_list, dict):
                        transactions = [tx_list]
                        
                # Extract current balance
                if "extracted_current_balance" in parsed:
                    bal = parsed["extracted_current_balance"]
                    if bal is not None:
                        try:
                            extracted_current_balance = float(bal)
                        except (ValueError, TypeError):
                            pass
                            
                # Extract debts list
                if "extracted_debts" in parsed:
                    debts_list = parsed["extracted_debts"]
                    if isinstance(debts_list, list):
                        extracted_debts = debts_list
                    elif isinstance(debts_list, dict):
                        extracted_debts = [debts_list]
                        
                # Extract fees list
                if "extracted_fees" in parsed:
                    fees_list = parsed["extracted_fees"]
                    if isinstance(fees_list, list):
                        extracted_fees = fees_list
                    elif isinstance(fees_list, dict):
                        extracted_fees = [fees_list]
                        
            elif isinstance(parsed, list):
                transactions = parsed
                
            return {
                "transactions": transactions,
                "extracted_current_balance": extracted_current_balance,
                "extracted_debts": extracted_debts,
                "extracted_fees": extracted_fees
            }
        except Exception as e:
            print(f"Error extracting fields from parsed JSON: {e}. Parsed object: {parsed}")
            return {
                "transactions": [],
                "extracted_current_balance": None,
                "extracted_debts": [],
                "extracted_fees": []
            }

    def parse_text(self, text: str) -> dict:
        """Parses a text description of transactions."""
        if not config.GEMINI_API_KEY:
            return {
                "transactions": [self._fallback_parse_text(text)],
                "extracted_current_balance": None,
                "extracted_debts": [],
                "extracted_fees": []
            }
            
        categories_map = config.load_categories_map()
        prompt = self._get_prompt(categories_map)
        
        try:
            model = genai.GenerativeModel(self.model_name)
            response = model.generate_content(
                contents=[prompt, f"User Input Text: {text}"],
                generation_config={"response_mime_type": "application/json"}
            )
            return self._normalize_response(response.text)
        except Exception as e:
            print(f"Error calling Gemini for text parsing: {e}")
            return {
                "transactions": [self._fallback_parse_text(text)],
                "extracted_current_balance": None,
                "extracted_debts": [],
                "extracted_fees": []
            }

    def parse_image(self, image_path: str) -> dict:
        """Parses a screenshot of transactions using vision model."""
        if not config.GEMINI_API_KEY:
            return {
                "transactions": [],
                "extracted_current_balance": None,
                "extracted_debts": [],
                "extracted_fees": []
            }
            
        categories_map = config.load_categories_map()
        prompt = self._get_prompt(categories_map)
        
        try:
            img = Image.open(image_path)
            model = genai.GenerativeModel(self.model_name)
            response = model.generate_content(
                contents=[prompt, img, "Analyze this screenshot. Extract all discrete transaction rows and check if there is an account balance displayed on the page."],
                generation_config={"response_mime_type": "application/json"}
            )
            return self._normalize_response(response.text)
        except Exception as e:
            print(f"Error calling Gemini for image parsing: {e}")
            raise e

    def parse_document(self, file_path: str) -> dict:
        """Parses a document (like PDF) using Gemini API."""
        if not config.GEMINI_API_KEY:
            return {
                "transactions": [],
                "extracted_current_balance": None,
                "extracted_debts": [],
                "extracted_fees": []
            }
            
        categories_map = config.load_categories_map()
        prompt = self._get_prompt(categories_map)
        
        try:
            uploaded_file = genai.upload_file(path=file_path)
            model = genai.GenerativeModel(self.model_name)
            response = model.generate_content(
                contents=[prompt, uploaded_file, "Extract all discrete transaction rows and check if there is a current account balance displayed in the document."],
                generation_config={"response_mime_type": "application/json"}
            )
            try:
                uploaded_file.delete()
            except Exception as del_err:
                print(f"Non-critical error deleting uploaded file: {del_err}")
                
            return self._normalize_response(response.text)
        except Exception as e:
            print(f"Error calling Gemini for document parsing: {e}")
            raise e

    def _fallback_parse_text(self, text: str) -> dict:
        """Simple rule-based fallback parser in case API is unavailable."""
        categories_map = config.load_categories_map()
        
        amount = 0.0
        words = text.split()
        for w in words:
            clean_w = w.replace("₪", "").replace(",", "")
            try:
                amount = float(clean_w)
                break
            except ValueError:
                continue
                
        category = "other"
        description = text
        for cat, keywords in categories_map.items():
            for kw in keywords:
                if kw in text:
                    category = cat
                    break
            if category != "other":
                break
                
        is_income = any(x in text for x in ["הכנסה", "הפקדה", "קיבלתי", "משכורת", "החזר"])
        
        return {
            "amount": amount,
            "category": category,
            "description": description,
            "is_income": is_income,
            "date": datetime.date.today().isoformat(),
            "confidence": 0.5
        }

    def apply_transactions(self, transactions: list[dict], extracted_current_balance: float = None) -> dict:
        """Saves a list of transactions to history and updates master balance."""
        history = config.load_transaction_history()
        status = config.load_master_status()
        
        # Apply transactions to history
        for tx in transactions:
            if "amount" not in tx or tx.get("amount", 0.0) <= 0:
                continue
            tx["timestamp"] = datetime.datetime.now().isoformat()
            history.append(tx)
            
            # Update balance cumulatively ONLY if we do not overwrite it directly
            if extracted_current_balance is None:
                amount = tx.get("amount", 0.0)
                if tx.get("is_income", False):
                    status["current_balance"] = status.get("current_balance", 0.0) + amount
                else:
                    status["current_balance"] = status.get("current_balance", 0.0) - amount
                    
        # Overwrite current balance directly if extracted from the page (this keeps עו"ש in sync!)
        if extracted_current_balance is not None:
            status["current_balance"] = extracted_current_balance
            
        config.save_transaction_history(history)
        config.save_master_status(status)
        return status
