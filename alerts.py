from typing import List, Dict, Any
from datetime import datetime
import asyncio

class AlertSystem:
    def __init__(self):
        self.active_alerts = []
        self.alert_history = []
        
    async def monitor_price(self, platform, manager):
        """Monitor price for alerts"""
        while True:
            await asyncio.sleep(5)  # Check every 5 seconds
            
            if not platform or not self.active_alerts:
                continue
                
            current_price = platform.get_full_gold_price_data()
            
            for alert in self.active_alerts[:]:  # Copy for safe iteration
                triggered = False
                message = ""
                
                if alert["type"] == "above" and current_price["price_per_gram"] >= alert["threshold"]:
                    triggered = True
                    message = f"Gold price reached ${alert['threshold']:.2f}/g (currently ${current_price['price_per_gram']:.2f})"
                    
                elif alert["type"] == "below" and current_price["price_per_gram"] <= alert["threshold"]:
                    triggered = True
                    message = f"Gold price fell to ${alert['threshold']:.2f}/g (currently ${current_price['price_per_gram']:.2f})"
                
                if triggered:
                    # Send alert via WebSocket
                    await manager.broadcast_safe(json.dumps({
                        "type": "alert",
                        "alert_id": alert["id"],
                        "message": message,
                        "price": current_price["price_per_gram"],
                        "threshold": alert["threshold"],
                        "timestamp": time.time()
                    }))
                    
                    # Move to history
                    alert["triggered_at"] = time.time()
                    self.alert_history.append(alert)
                    self.active_alerts.remove(alert)
    
    def create_alert(self, user_id: str, alert_type: str, threshold: float, name: str = ""):
        alert_id = f"alert_{int(time.time())}_{user_id}"
        
        alert = {
            "id": alert_id,
            "user_id": user_id,
            "type": alert_type,  # "above" or "below"
            "threshold": threshold,
            "name": name or f"Price {alert_type} ${threshold:.2f}",
            "created_at": time.time(),
            "active": True
        }
        
        self.active_alerts.append(alert)
        return alert
    
    def get_user_alerts(self, user_id: str):
        return {
            "active": [a for a in self.active_alerts if a["user_id"] == user_id],
            "history": [a for a in self.alert_history if a["user_id"] == user_id]
        }