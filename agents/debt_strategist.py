import config
from agents.market_data import get_market_rates

class DebtStrategistAgent:
    def __init__(self):
        pass
        
    def analyze_debts(self) -> dict:
        """
        Analyzes debts listed in the Master_Financial_Status.json.
        Integrates live market rates (Prime, inflation) to calculate real interest.
        Runs simulation for Snowball, Avalanche, and Debt Consolidation.
        """
        status = config.load_master_status()
        debts = status.get("debts", [])
        
        if not debts:
            return {
                "has_debts": False,
                "total_debt": 0.0,
                "total_monthly_payment": 0.0,
                "message": "אין לך חובות או הלוואות פעילים כרגע. מצוין!",
                "simulations": {},
                "consolidation": {}
            }
            
        market = get_market_rates()
        prime_rate = market.get("prime_rate", 5.25)
        inflation_rate = market.get("inflation_rate", 1.9)
        
        total_debt = sum((d.get("amount") or 0.0) for d in debts)
        total_monthly_payment = sum((d.get("monthly_payment") or 0.0) for d in debts)
        
        # Parse and calculate effective interest rate for each debt
        parsed_debts = []
        for d in debts:
            name = d.get("name", "חוב")
            principal = d.get("amount") or 0.0
            min_payment = d.get("monthly_payment") or 0.0
            nominal_interest = d.get("interest_rate") or 0.0
            interest_type = d.get("interest_type", "fixed")
            is_linked = d.get("is_linked_to_cpi", False)
            
            # Calculate effective interest rate (annual)
            # If prime, interest_rate is spread over Prime (e.g. if prime is 5.25%, and loan is Prime+2%, interest_rate is 7.25%)
            # If the interest rate is stored as nominal, we use it directly, but adjust for prime-linkages if specified
            eff_rate = nominal_interest
            if interest_type == "prime":
                # If interest is stored as spread (e.g. +1.5%), nominal is spread.
                # If nominal interest is already high (e.g. > 5%), it might be the total. 
                # Let's assume if it is <= 5%, it's a spread over Prime. If it is > 5%, it's already the total rate.
                if nominal_interest <= 5.0:
                    eff_rate = prime_rate + nominal_interest
                else:
                    eff_rate = nominal_interest
                    
            # If linked to CPI, we add the inflation rate to the effective calculation
            if is_linked:
                eff_rate += inflation_rate
                
            parsed_debts.append({
                "name": name,
                "principal": principal,
                "min_payment": min_payment,
                "nominal_interest": nominal_interest,
                "effective_interest": eff_rate,
                "interest_type": interest_type,
                "is_linked_to_cpi": is_linked
            })
            
        # Run simulations (Snowball vs Avalanche)
        # We assume the user can add an extra ₪1,000 acceleration payment monthly
        extra_payment = 1000.0
        
        snowball_sim = self._simulate_payoff(parsed_debts, "snowball", extra_payment)
        avalanche_sim = self._simulate_payoff(parsed_debts, "avalanche", extra_payment)
        
        # Consolidation simulation
        # Consolidation loan rate: let's assume we get a consolidation loan at Prime + 1% = 6.25%
        consol_rate = prime_rate + 1.0
        consol_result = self._simulate_consolidation(total_debt, parsed_debts, consol_rate)
        
        # Build message in Hebrew
        report = []
        for idx, d in enumerate(parsed_debts, 1):
            linked_str = " (צמוד למדד)" if d["is_linked_to_cpi"] else ""
            type_str = f"ריבית {d['interest_type']}"
            report.append(f"{idx}. **{d['name']}**: יתרה ₪{d['principal']:,.2f} | החזר חודשי: ₪{d['min_payment']:,.2f} | ריבית אפקטיבית: {d['effective_interest']:.2f}% ({type_str}){linked_str}")
            
        debt_details = "\n".join(report)
        
        # Text details for methods
        snowball_months = snowball_sim["months"]
        snowball_interest = snowball_sim["total_interest"]
        avalanche_months = avalanche_sim["months"]
        avalanche_interest = avalanche_sim["total_interest"]
        
        savings_interest = snowball_interest - avalanche_interest
        best_method = "מפולת שלגים" if avalanche_interest < snowball_interest else "כדור השלג"
        
        message = f"""
סך החובות שלך עומד על: **₪{total_debt:,.2f}**.
ההחזר החודשי המינימלי הכולל הוא: **₪{total_monthly_payment:,.2f}**.

🔍 **פירוט החובות הנוכחי (משולב נתוני שוק: פריים = {prime_rate}%, אינפלציה = {inflation_rate}%):**
{debt_details}

---

🛡️ **סימולציית אסטרטגיות חיסול חובות (בתוספת ₪{extra_payment:,.2f} בחודש):**

1. ❄️ **שיטת כדור השלג** (סגירת החוב הקטן ביותר תחילה):
   - משך חיסול כולל: **{snowball_months} חודשים**
   - סך ריביות והצמדה שתשלם: **₪{snowball_interest:,.2f}**

2. ⚡ **שיטת מפולת השלגים** (סגירת הריבית הגבוהה ביותר תחילה):
   - משך חיסול כולל: **{avalanche_months} חודשים**
   - סך ריביות והצמדה שתשלם: **₪{avalanche_interest:,.2f}**

💡 בבחירה בשיטת **{best_method}**, תחסוך **₪{abs(savings_interest):,.2f}** בתשלומי ריבית ועמלות!

---

🤝 **המלצת איחוד חובות (Debt Consolidation):**
{consol_result['message']}
"""
        return {
            "has_debts": True,
            "total_debt": total_debt,
            "total_monthly_payment": total_monthly_payment,
            "message": message.strip(),
            "simulations": {
                "snowball": snowball_sim,
                "avalanche": avalanche_sim
            },
            "consolidation": consol_result
        }

    def _simulate_payoff(self, debts: list, strategy: str, extra_payment: float) -> dict:
        """Simulates payoff month by month."""
        import copy
        
        # Deep copy to not modify original
        sim_debts = copy.deepcopy(debts)
        
        # Sort based on strategy
        if strategy == "snowball":
            # Smallest balance first
            sim_debts = sorted(sim_debts, key=lambda x: x["principal"])
        elif strategy == "avalanche":
            # Highest interest rate first
            sim_debts = sorted(sim_debts, key=lambda x: x["effective_interest"], reverse=True)
            
        months = 0
        total_interest_paid = 0.0
        
        # Simulation loop (max 30 years to avoid infinite loop)
        while any(d["principal"] > 0 for d in sim_debts) and months < 360:
            months += 1
            
            # 1. Apply monthly interest
            for d in sim_debts:
                if d["principal"] > 0:
                    interest_this_month = d["principal"] * (d["effective_interest"] / 100.0 / 12.0)
                    d["principal"] += interest_this_month
                    total_interest_paid += interest_this_month
            
            # 2. Determine cash available for payments
            # Minimum payments required for active debts
            min_req = sum(min(d["min_payment"], d["principal"]) for d in sim_debts if d["principal"] > 0)
            total_cash = min_req + extra_payment
            
            # 3. Pay minimums first
            for d in sim_debts:
                if d["principal"] > 0:
                    pay = min(d["min_payment"], d["principal"])
                    d["principal"] -= pay
                    total_cash -= pay
            
            # 4. Apply leftover cash and extra payment to the priority debt
            for d in sim_debts:
                if d["principal"] > 0:
                    extra_applied = min(total_cash, d["principal"])
                    d["principal"] -= extra_applied
                    total_cash -= extra_applied
                    if total_cash <= 0:
                        break
                        
        return {
            "months": months,
            "total_interest": total_interest_paid
        }

    def _simulate_consolidation(self, total_debt: float, parsed_debts: list, consol_rate: float) -> dict:
        """Simulates if taking a single low-interest loan to close others is beneficial."""
        # Calculate weighted average interest rate of current debts
        total_min_payment = sum(d["min_payment"] for d in parsed_debts)
        
        if total_debt == 0:
            return {"is_worth_it": False, "message": "אין חובות לאיחוד."}
            
        weighted_interest = sum(d["principal"] * d["effective_interest"] for d in parsed_debts) / total_debt
        
        # We consolidate into a 5-year loan (60 months)
        # Amortized monthly payment formula: P * (r * (1+r)^n) / ((1+r)^n - 1)
        r = consol_rate / 100.0 / 12.0
        n = 60
        
        if r > 0:
            new_monthly_payment = total_debt * (r * (1 + r)**n) / ((1 + r)**n - 1)
        else:
            new_monthly_payment = total_debt / n
            
        total_payment_consolidated = new_monthly_payment * n
        total_interest_consolidated = total_payment_consolidated - total_debt
        
        # Calculate current remaining interest estimation (rough approximation over average 36 months)
        approx_months = 36
        approx_current_interest = total_debt * (weighted_interest / 100.0) * (approx_months / 12.0) / 2.0 # divided by 2 as balance decreases
        
        is_worth_it = consol_rate < weighted_interest and new_monthly_payment < total_min_payment
        
        if is_worth_it:
            monthly_saving = total_min_payment - new_monthly_payment
            msg = f"✅ **מומלץ לבצע איחוד חובות!**\n" \
                  f"הריבית הממוצעת המשוקללת שלך היא **{weighted_interest:.2f}%**. אנו מציעים לאחד את כלל החובות להלוואה אחת של **₪{total_debt:,.2f}** בריבית של **{consol_rate:.2f}%** (פריים + 1.0%) לפריסה של 60 חודשים:\n" \
                  f"- ההחזר החודשי ירד מ-₪{total_min_payment:,.2f} ל-**₪{new_monthly_payment:,.2f}** (חיסכון חודשי של **₪{monthly_saving:,.2f}** תזרימית!).\n" \
                  f"- מומלץ לפנות לבנק או לחברת האשראי ולהציע פירעון מוקדם של החובות היקרים לטובת הלוואה מאוחדת זו."
        else:
            msg = f"❌ **לא מומלץ לאחד חובות כעת.**\n" \
                  f"הריבית המשוקללת הנוכחית שלך היא **{weighted_interest:.2f}%**, והצעות איחוד חובות בשוק יעמדו על כ-{consol_rate:.2f}%. " \
                  f"עדיף להמשיך להחזיר את החובות הקיימים בשיטת מפולת השלגים."
                  
        return {
            "is_worth_it": is_worth_it,
            "weighted_interest": weighted_interest,
            "consol_rate": consol_rate,
            "new_monthly_payment": new_monthly_payment,
            "monthly_saving": max(0.0, total_min_payment - new_monthly_payment),
            "message": msg
        }

    def get_payoff_plan(self, strategy: str = None) -> str:
        """Helper for backwards compatibility or quick bot replies."""
        res = self.analyze_debts()
        return res.get("message", "לא ניתן לחשב תוכנית החזר.")
