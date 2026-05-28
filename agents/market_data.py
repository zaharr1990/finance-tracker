import os
import json
import datetime
from pathlib import Path
import google.generativeai as genai
import config

CACHE_PATH = Path(config.DATA_DIR) / "Market_Data.json"

# Configure the Gemini API
if config.GEMINI_API_KEY:
    genai.configure(api_key=config.GEMINI_API_KEY)

def get_market_rates() -> dict:
    """
    Returns the current Israel financial market rates:
    - boi_rate (Bank of Israel interest rate)
    - prime_rate (Prime rate)
    - inflation_rate (CPI annual inflation rate)
    - updated_date (date of updates)
    Uses cached values if updated today, otherwise queries Gemini.
    """
    today_str = datetime.date.today().isoformat()
    
    # Try loading from cache
    if CACHE_PATH.exists():
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            # If updated today or within the last 24h, return cache
            if data.get("updated_date") == today_str:
                return data
        except Exception as e:
            print(f"Error reading market data cache: {e}")

    # Fallback default values (from latest web search on May 2026)
    default_rates = {
        "boi_rate": 3.75,
        "prime_rate": 5.25,
        "inflation_rate": 1.9,
        "updated_date": today_str
    }

    if not config.GEMINI_API_KEY:
        save_market_rates(default_rates)
        return default_rates

    # Attempt to query Gemini for real-time rates
    try:
        model = genai.GenerativeModel("gemini-2.5-flash-lite")
        prompt = f"""
        As of today {today_str}, what is the official Bank of Israel interest rate, the Prime rate, and the annual inflation rate (CPI) in Israel?
        Return ONLY a JSON object with these exact keys:
        - "boi_rate": float (e.g. 3.75)
        - "prime_rate": float (e.g. 5.25)
        - "inflation_rate": float (e.g. 1.9)
        - "updated_date": string (YYYY-MM-DD)
        """
        response = model.generate_content(
            contents=[prompt],
            generation_config={"response_mime_type": "application/json"}
        )
        
        parsed = json.loads(response.text.strip())
        
        # Validate structure
        if all(k in parsed for k in ["boi_rate", "prime_rate", "inflation_rate"]):
            parsed["updated_date"] = today_str # force current date
            save_market_rates(parsed)
            return parsed
    except Exception as e:
        print(f"Error fetching live market data via Gemini: {e}. Using fallback defaults.")
        
    save_market_rates(default_rates)
    return default_rates

def save_market_rates(data: dict):
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error writing market data cache: {e}")

if __name__ == "__main__":
    # Quick test
    rates = get_market_rates()
    print("Market Rates in Israel:", rates)
