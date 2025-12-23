# Remove pandas import and update the CSV parsing method
from datetime import datetime, timedelta
import math
import random
import csv
import time
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
import requests

# ======================================================
# ENHANCED DATA STRUCTURES
# ======================================================

@dataclass
class TransactionEvent:
    purchase_amount: float
    round_up: float
    timestamp: float = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = time.time()

@dataclass
class GoldBuyEvent:
    usd_used: float
    grams_to_user: float
    grams_at_spot: float
    price_at_buy: float
    timestamp: float = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = time.time()

@dataclass
class GoldSellEvent:
    grams_sold: float
    usd_returned: float
    price_at_sell: float
    timestamp: float = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = time.time()

# ======================================================
# ENHANCED YAHOO FINANCE PRICE PROVIDER WITH DAILY CHANGE
# ======================================================

class ResilientYahooGold:
    """Enhanced Yahoo Finance with circuit breaker pattern, caching, and price change tracking"""

    def __init__(self, cache_duration: int = 60):  # 1 minute cache
        self.url = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F"
        self._last_price_data = None
        self._last_fetch = 0
        self._failures = 0
        self._cache_duration = cache_duration
        self._circuit_open = False
        self._circuit_reset_time = 0

    def get_gold_price_data(self) -> Dict[str, Any] | None:
        """Get comprehensive gold price data including daily change"""
        # Circuit breaker check
        if self._circuit_open:
            if time.time() - self._circuit_reset_time < 60:
                print("[CIRCUIT] Breaker open - using cached price")
                return self._last_price_data
            self._circuit_open = False
            print("[CIRCUIT] Breaker closed - retrying live price")

        # Cache check
        if self._last_price_data and (time.time() - self._last_fetch) < self._cache_duration:
            return self._last_price_data

        # Try to fetch live price
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
        }

        for attempt in range(3):
            try:
                resp = requests.get(self.url, headers=headers, timeout=10)
                data = resp.json()
                result = data["chart"]["result"][0]
                meta = result["meta"]
                
                # Current price per ounce
                price_per_ounce = meta["regularMarketPrice"]
                price_per_gram = price_per_ounce / 31.1035
                
                # Get previous close
                previous_close = meta.get("previousClose", price_per_ounce)
                if previous_close == 0:
                    previous_close = price_per_ounce
                
                # Calculate changes
                change_dollar = price_per_ounce - previous_close
                change_percent = (change_dollar / previous_close) * 100 if previous_close != 0 else 0
                
                # Get market time
                market_time = time.strftime('%H:%M:%S', time.localtime(meta.get("regularMarketTime", time.time())))
                
                price_data = {
                    "price_per_gram": price_per_gram,
                    "price_per_ounce": price_per_ounce,
                    "change_percent": change_percent,
                    "change_dollar": change_dollar,
                    "previous_close": previous_close,
                    "market_time": market_time,
                    "timestamp": time.time()
                }
                
                self._last_price_data = price_data
                self._last_fetch = time.time()
                self._failures = 0
                
                # Log the price change
                change_symbol = "▲" if change_dollar >= 0 else "▼"
                change_color = "GREEN" if change_dollar >= 0 else "RED"
                print(f"[PRICE] Live gold: ${price_per_gram:.2f}/g {change_symbol} {change_percent:+.2f}% ({change_dollar:+.2f}) [{change_color}]")
                
                return price_data
                
            except Exception as e:
                self._failures += 1
                print(f"[WARN] Yahoo attempt {attempt+1}/3 failed: {e}")
                time.sleep(0.5)

        # Open circuit after multiple failures
        if self._failures >= 3:
            self._circuit_open = True
            self._circuit_reset_time = time.time()
            print("[CIRCUIT] Opening circuit breaker for Yahoo API")

        return self._last_price_data

    # Keep backward compatibility
    def get_price_per_gram(self) -> float | None:
        data = self.get_gold_price_data()
        return data["price_per_gram"] if data else None

    # ========== HISTORICAL DATA METHODS ==========
    
    def get_historical_data(self, period: str = "1mo", interval: str = "1d") -> List[Dict[str, Any]]:
        """
        Get historical gold price data from Yahoo Finance
        period: 1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max
        interval: 1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo, 3mo
        Returns list of {"date": str, "open": float, "high": float, "low": float, "close": float, "volume": int}
        """
        url = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F"
        params = {
            "range": period,
            "interval": interval,
            "includePrePost": "false",
            "events": "div%7Csplit%7Cearn"
        }
        
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "application/json",
            }
            
            response = requests.get(url, params=params, headers=headers, timeout=10)
            data = response.json()
            
            if "chart" in data and "result" in data["chart"]:
                result = data["chart"]["result"][0]
                
                # Extract timestamps and prices
                timestamps = result.get("timestamp", [])
                quotes = result.get("indicators", {}).get("quote", [{}])[0]
                
                historical_data = []
                for i in range(len(timestamps)):
                    timestamp = timestamps[i]
                    historical_data.append({
                        "timestamp": timestamp,
                        "date": datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d'),
                        "datetime": datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S'),
                        "open": quotes.get("open", [])[i] if i < len(quotes.get("open", [])) else None,
                        "high": quotes.get("high", [])[i] if i < len(quotes.get("high", [])) else None,
                        "low": quotes.get("low", [])[i] if i < len(quotes.get("low", [])) else None,
                        "close": quotes.get("close", [])[i] if i < len(quotes.get("close", [])) else None,
                        "volume": quotes.get("volume", [])[i] if i < len(quotes.get("volume", [])) else None,
                    })
                
                # Filter out None values and sort by date
                historical_data = [d for d in historical_data if d["close"] is not None]
                historical_data.sort(key=lambda x: x["timestamp"])
                
                print(f"[HISTORY] Retrieved {len(historical_data)} data points for period {period}")
                return historical_data
                
        except Exception as e:
            print(f"[ERROR] Failed to fetch historical data: {e}")
        
        return []

    def get_csv_historical_data(self, period: str = "1mo") -> List[Dict[str, Any]]:
        """Alternative method using Yahoo Finance CSV endpoint"""
        # Calculate date range based on period
        end_date = datetime.now()
        
        period_days = {
            "1d": 1, "5d": 5, "1mo": 30, "3mo": 90,
            "6mo": 180, "1y": 365, "2y": 730, "5y": 1825
        }.get(period, 30)
        
        start_date = end_date - timedelta(days=period_days)
        
        url = "https://query1.finance.yahoo.com/v7/finance/download/GC=F"
        params = {
            "period1": int(start_date.timestamp()),
            "period2": int(end_date.timestamp()),
            "interval": "1d",
            "events": "history",
            "includeAdjustedClose": "true"
        }
        
        try:
            headers = {"User-Agent": "Mozilla/5.0"}
            response = requests.get(url, params=params, headers=headers, timeout=10)
            
            if response.status_code == 200:  # Fixed: changed from statusCode to status_code
                # Parse CSV without pandas
                csv_data = response.text
                lines = csv_data.strip().split('\n')
                
                if len(lines) <= 1:
                    return []
                
                historical_data = []
                for line in lines[1:]:  # Skip header
                    parts = line.split(',')
                    if len(parts) >= 6:
                        try:
                            historical_data.append({
                                "date": parts[0],
                                "open": float(parts[1]),
                                "high": float(parts[2]),
                                "low": float(parts[3]),
                                "close": float(parts[4]),
                                "volume": int(float(parts[5])) if parts[5] != 'null' and parts[5] != '' else 0,
                                "adj_close": float(parts[6]) if len(parts) > 6 else float(parts[4])
                            })
                        except (ValueError, IndexError):
                            continue
                
                historical_data.sort(key=lambda x: x["date"])
                print(f"[CSV HISTORY] Retrieved {len(historical_data)} daily records for {period}")
                return historical_data
                
        except Exception as e:
            print(f"[ERROR] CSV historical data failed: {e}")
        
        return []

class GoldMarketSim:
    """Simple simulated gold market if Yahoo is down."""
    
    def __init__(self, initial_price: float = 60.0):
        self.price = initial_price
        self.previous_price = initial_price * random.uniform(0.98, 1.02)

    def next_price(self) -> float:
        move = random.uniform(-0.012, 0.012)
        if random.random() < 0.05:
            move += random.uniform(-0.03, 0.03)
        
        self.previous_price = self.price
        self.price = max(30.0, self.price * (1 + move))
        return self.price
    
    def get_price_data(self) -> Dict[str, Any]:
        """Get simulated price data with changes"""
        price_per_ounce = self.price * 31.1035
        previous_close = self.previous_price * 31.1035
        change_dollar = price_per_ounce - previous_close
        change_percent = (change_dollar / previous_close) * 100 if previous_close != 0 else 0
        
        return {
            "price_per_gram": self.price,
            "price_per_ounce": price_per_ounce,
            "change_percent": change_percent,
            "change_dollar": change_dollar,
            "previous_close": previous_close,
            "market_time": time.strftime('%H:%M:%S'),
            "timestamp": time.time()
        }

# ======================================================
# SIMPLIFIED PLATFORM ENGINE (FIXED VERSION)
# ======================================================

class EnhancedRoldPlatform:
    """ROLD v4.1 - Simplified platform for API"""
    
    def __init__(
        self,
        num_users: int = 10,
        threshold_usd_for_conversion: float = 100.0,
        min_vault_weight: float = 1.0,
        use_live_price: bool = True,
    ):
        self.use_live_price = use_live_price
        self.yahoo = ResilientYahooGold()
        self.market_sim = GoldMarketSim(initial_price=60.0)
        
        # Store price data history
        self.price_history: List[Dict[str, Any]] = []
        
        # Simple user data storage
        self.user_count = num_users
        self.vault_gold_grams = 0.0
        self.total_spread_grams = 0.0

    def get_full_gold_price_data(self) -> Dict[str, Any]:
        """Get comprehensive gold price data including changes"""
        if not self.use_live_price:
            sim_data = self.market_sim.get_price_data()
            sim_data["source"] = "Simulation"
            self.price_history.append(sim_data)
            return sim_data
        
        live_data = self.yahoo.get_gold_price_data()
        if live_data:
            live_data["source"] = "Yahoo Finance"
            self.price_history.append(live_data)
            return live_data
        
        # Fallback simulation
        sim_data = self.market_sim.get_price_data()
        sim_data["source"] = "Fallback Simulation"
        self.price_history.append(sim_data)
        return sim_data

    # ========== HISTORICAL DATA METHODS ==========
    
    def get_historical_gold_data(self, period: str = "1mo") -> Dict[str, Any]:
        """
        Get historical gold data for charting
        Returns: {
            "period": str,
            "data_points": int,
            "current_price": float,
            "change_percent": float,
            "change_dollar": float,
            "data": List[Dict],
            "timestamp": float,
            "source": str
        }
        """
        if not self.use_live_price:
            # Generate simulated historical data
            return self._generate_simulated_history(period)
        
        # Try to get live historical data
        historical_data = self.yahoo.get_historical_data(period=period)
        
        if not historical_data or len(historical_data) < 2:
            # Fallback to CSV method
            historical_data = self.yahoo.get_csv_historical_data(period=period)
        
        # If still no data, generate simulated
        if not historical_data or len(historical_data) < 2:
            print(f"[WARN] No historical data available, using simulation for {period}")
            return self._generate_simulated_history(period)
        
        # Get current price for comparison
        current_price_data = self.get_full_gold_price_data()
        current_price = current_price_data.get("price_per_gram", 60.0)
        
        # Calculate statistics
        if historical_data:
            # Filter to get valid closes
            valid_data = [d for d in historical_data if d.get("close") is not None]
            if not valid_data:
                return self._generate_simulated_history(period)
                
            closes = [d["close"] for d in valid_data]
            current_close = closes[-1] if closes else current_price
            previous_close = closes[0] if len(closes) > 1 else current_close
            
            change_dollar = current_close - previous_close
            change_percent = (change_dollar / previous_close * 100) if previous_close != 0 else 0
            
            # Limit data points to reasonable number for charting
            max_points = 100
            if len(valid_data) > max_points:
                # Sample data points evenly
                step = len(valid_data) // max_points
                valid_data = valid_data[::max(1, step)]
            
            return {
                "period": period,
                "data_points": len(valid_data),
                "current_price": current_close,
                "change_percent": round(change_percent, 2),
                "change_dollar": round(change_dollar, 2),
                "data": valid_data,
                "timestamp": time.time(),
                "source": "Yahoo Finance"
            }
        
        return self._generate_simulated_history(period)
    
    def _generate_simulated_history(self, period: str) -> Dict[str, Any]:
        """Generate simulated historical data when live data is unavailable"""
        # Determine number of data points based on period
        period_days = {
            "1d": 1, "5d": 5, "1mo": 30, "3mo": 90,
            "6mo": 180, "1y": 365, "2y": 730, "5y": 1825
        }.get(period, 30)
        
        # Get current price for baseline
        current_price_data = self.get_full_gold_price_data()
        base_price = current_price_data.get("price_per_gram", 60.0)
        
        historical_data = []
        current_date = datetime.now() - timedelta(days=period_days)
        
        # Start with some random variation from base price
        price = base_price * random.uniform(0.95, 1.05)
        
        for i in range(period_days):
            # Simulate daily price movement (random walk)
            daily_change = random.uniform(-0.02, 0.02)
            
            # 10% chance of larger market move
            if random.random() < 0.1:
                daily_change += random.uniform(-0.03, 0.03)
            
            # Ensure price doesn't go too low
            price = max(30.0, price * (1 + daily_change))
            
            # Generate OHLC data with realistic spreads
            open_price = price * random.uniform(0.995, 1.005)
            high_price = max(open_price, price) * random.uniform(1.0, 1.015)
            low_price = min(open_price, price) * random.uniform(0.985, 1.0)
            close_price = price
            
            historical_data.append({
                "date": (current_date + timedelta(days=i)).strftime('%Y-%m-%d'),
                "timestamp": int((current_date + timedelta(days=i)).timestamp()),
                "datetime": (current_date + timedelta(days=i)).strftime('%Y-%m-%d %H:%M:%S'),
                "open": round(open_price, 2),
                "high": round(high_price, 2),
                "low": round(low_price, 2),
                "close": round(close_price, 2),
                "volume": random.randint(100000, 500000)
            })
        
        # Calculate statistics
        if historical_data:
            closes = [d["close"] for d in historical_data]
            current = closes[-1] if closes else base_price
            previous = closes[0] if len(closes) > 1 else current
            
            # Limit to reasonable number of points
            max_points = 100
            if len(historical_data) > max_points:
                step = len(historical_data) // max_points
                historical_data = historical_data[::max(1, step)]
        
        return {
            "period": period,
            "data_points": len(historical_data),
            "current_price": round(current, 2),
            "change_percent": round(((current - previous) / previous * 100), 2),
            "change_dollar": round(current - previous, 2),
            "data": historical_data,
            "timestamp": time.time(),
            "source": "Simulation"
        }

    def simulate_day(self, day_index: int) -> None:
        """Simple daily simulation"""
        price_data = self.get_full_gold_price_data()
        print(f"Day {day_index}: ${price_data['price_per_gram']:.2f}/g "
              f"{'▲' if price_data['change_dollar'] >= 0 else '▼'} "
              f"{abs(price_data['change_percent']):.2f}%")

    def simulate(self, days: int = 7) -> None:
        """Run simulation"""
        print(f"\nSimulating {days} days...")
        for d in range(1, days + 1):
            self.simulate_day(d)
        print("Simulation complete!")

# Create aliases for API compatibility
RoldPlatform = EnhancedRoldPlatform
RoldUser = None  # Placeholder since we simplified

# ======================================================
# MAIN EXECUTION
# ======================================================

if __name__ == "__main__":
    # Quick test
    platform = EnhancedRoldPlatform(use_live_price=True)
    price_data = platform.get_full_gold_price_data()
    if price_data:
        print(f"\nCurrent Gold Price:")
        print(f"  Per gram: ${price_data['price_per_gram']:.2f}")
        print(f"  Per ounce: ${price_data['price_per_ounce']:.2f}")
        print(f"  Change: {'▲' if price_data['change_dollar'] >= 0 else '▼'} "
              f"{abs(price_data['change_percent']):.2f}% (${abs(price_data['change_dollar']):.2f})")
        print(f"  Source: {price_data.get('source', 'Unknown')}")
        print(f"  Time: {price_data.get('market_time', 'N/A')}")
    
    # Test historical data
    print("\nTesting Historical Data...")
    historical_data = platform.get_historical_gold_data(period="1mo")
    if historical_data:
        print(f"Retrieved {historical_data['data_points']} data points for {historical_data['period']}")
        print(f"Current price: ${historical_data['current_price']:.2f}")
        print(f"Change: {historical_data['change_percent']:.2f}% (${historical_data['change_dollar']:.2f})")
        print(f"Source: {historical_data['source']}")
        if historical_data['data']:
            print(f"Sample data point: {historical_data['data'][0]}")