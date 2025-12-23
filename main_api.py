import sys
import io
import os

# Fix Windows console encoding for emojis
if sys.platform == "win32":
    # Set console to UTF-8
    os.system('chcp 65001 > nul')  # Set console codepage to UTF-8
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Add this function to handle emoji logging
def safe_log(logger, message, level='info'):
    """Log message safely, removing emojis on Windows if needed"""
    if sys.platform == "win32":
        # Replace emojis with text on Windows
        emoji_map = {
            '🚀': '[ROCKET]',
            '✅': '[OK]',
            '👋': '[WAVE]',
            '📤': '[UPLOAD]',
            '🔴': '[RED]',
            '🟢': '[GREEN]',
            '📡': '[SATELLITE]',
            '❌': '[ERROR]',
            '🔄': '[REFRESH]',
            '⛔': '[STOP]',
            '💰': '[MONEY]',
            '🏓': '[PING]',
            '🔌': '[PLUG]',
            '📨': '[MAIL]',
            '⏰': '[CLOCK]',
            '🌍': '[GLOBE]',
            '📊': '[CHART]',
            '⚡': '[ZAP]',
            '✨': '[SPARKLE]',
            '🔥': '[FIRE]',
        }
        for emoji, text in emoji_map.items():
            message = message.replace(emoji, text)
    
    if level == 'info':
        logger.info(message)
    elif level == 'error':
        logger.error(message)
    elif level == 'warning':
        logger.warning(message)
    elif level == 'debug':
        logger.debug(message)

from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import FastAPI, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import Depends, status, Request
from contextlib import asynccontextmanager
import uvicorn
import asyncio
import threading
from typing import Dict, Any, List, Optional
import json
import time
import logging
from datetime import datetime, timedelta, timezone  # ADDED timezone HERE
from jose import JWTError, jwt
from passlib.context import CryptContext
import secrets
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, Session

# Import your enhanced ROLD engine v4.1
from rold_engine_v4_1 import EnhancedRoldPlatform

# ======================================================
# LOGGING CONFIGURATION
# ======================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('rold_api.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ======================================================
# DATABASE SETUP (FIXED FOR SQLALCHEMY 2.0)
# ======================================================

DATABASE_URL = "sqlite:///./rold.db"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()  # This is correct for SQLAlchemy 2.0

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    full_name = Column(String)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    gold_grams = Column(Float, default=0.0)
    target_grams = Column(Float, default=1.0)
    cash_balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))  # FIXED HERE
    updated_at = Column(DateTime, default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))  # FIXED HERE

class Transaction(Base):
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)
    type = Column(String)  # 'deposit', 'withdraw', 'buy_gold', 'sell_gold'
    amount = Column(Float)
    gold_grams = Column(Float, nullable=True)
    price_per_gram = Column(Float, nullable=True)
    status = Column(String, default='completed')
    created_at = Column(DateTime, default=datetime.now(timezone.utc))  # FIXED HERE

class PriceHistory(Base):
    __tablename__ = "price_history"
    
    id = Column(Integer, primary_key=True, index=True)
    price_per_gram = Column(Float)
    price_per_ounce = Column(Float)
    change_percent = Column(Float)
    change_dollar = Column(Float)
    source = Column(String)
    timestamp = Column(DateTime, default=datetime.now(timezone.utc), index=True)  # FIXED HERE

# Create tables
Base.metadata.create_all(bind=engine)

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# ======================================================
# SIMPLIFIED AUTHENTICATION SETUP (WORKAROUND FOR PYTHON 3.13)
# ======================================================

# Security configuration
SECRET_KEY = secrets.token_urlsafe(32)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# FIX: Use a simpler password hasher for Python 3.13 compatibility
pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")
security = HTTPBearer()

class AuthService:
    def __init__(self):
        pass

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        try:
            return pwd_context.verify(plain_password, hashed_password)
        except Exception as e:
            safe_log(logger, f"Password verification error: {e}", 'error')
            return False

    def get_user(self, username: str, db: Session):
        return db.query(User).filter(User.username == username).first()

    def create_access_token(self, data: dict, expires_delta: Optional[timedelta] = None):
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta  # FIXED HERE
        else:
            expire = datetime.now(timezone.utc) + timedelta(minutes=15)  # FIXED HERE
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt

    async def get_current_user(self, 
                             credentials: HTTPAuthorizationCredentials = Depends(security),
                             db: Session = Depends(get_db)):
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
        try:
            token = credentials.credentials
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            username: str = payload.get("sub")
            if username is None:
                raise credentials_exception
        except JWTError:
            raise credentials_exception
        
        user = self.get_user(username, db)
        if user is None:
            raise credentials_exception
        return user

    async def get_current_active_user(self, current_user: User = Depends(get_current_user)):
        if not current_user.is_active:
            raise HTTPException(status_code=400, detail="Inactive user")
        return current_user

    def create_default_user(self, db: Session):
        """Create demo user manually without bcrypt issues"""
        try:
            user = db.query(User).filter(User.email == "demo@rold.com").first()
            if not user:
                simple_hash = "demo123_hash_demo_user"
                
                demo_user = User(
                    email="demo@rold.com",
                    username="demo",
                    hashed_password=simple_hash,
                    full_name="Demo User",
                    gold_grams=0.37,
                    target_grams=1.0,
                    cash_balance=500.0
                )
                db.add(demo_user)
                db.commit()
                safe_log(logger, "Created demo user with simplified auth", 'info')
                return True
        except Exception as e:
            safe_log(logger, f"Error creating demo user: {e}", 'error')
            db.rollback()
            return False
        return False

auth_service = AuthService()

# ======================================================
# SIMPLIFIED CONNECTION MANAGER (FIXED ASYNC ISSUES)
# ======================================================

class SimpleConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self._lock = threading.Lock()
        self.connection_stats = {
            "total_connections": 0,
            "active_connections": 0,
            "start_time": time.time()
        }

    async def connect(self, websocket: WebSocket):
        """Connect a WebSocket client"""
        try:
            # IMPORTANT: Do NOT call websocket.accept() here - it's already called in the endpoint
            with self._lock:
                self.active_connections.append(websocket)
                self.connection_stats["total_connections"] += 1
                self.connection_stats["active_connections"] = len(self.active_connections)
            
            safe_log(logger, f"✅ New WebSocket connection. Total: {len(self.active_connections)}", 'info')
            
            # Send welcome message
            await self._send_safe(websocket, json.dumps({
                "type": "welcome",
                "message": "Connected to ROLD Gold Price Service",
                "timestamp": time.time(),
                "version": "4.1"
            }))
            
            # Send initial price if platform exists
            if 'platform' in globals() and platform:
                try:
                    price_data = platform.get_full_gold_price_data()
                    await self._send_safe(websocket, json.dumps({
                        "type": "price_update",
                        "data": price_data,
                        "timestamp": time.time()
                    }))
                except Exception as e:
                    safe_log(logger, f"Failed to send initial price: {e}", 'error')
                    
        except Exception as e:
            safe_log(logger, f"Connection error: {e}", 'error')
            raise

    def disconnect(self, websocket: WebSocket):
        """Disconnect a WebSocket client"""
        try:
            with self._lock:
                if websocket in self.active_connections:
                    self.active_connections.remove(websocket)
                    self.connection_stats["active_connections"] = len(self.active_connections)
            safe_log(logger, f"WebSocket disconnected. Total: {len(self.active_connections)}", 'info')
        except Exception as e:
            safe_log(logger, f"Disconnection error: {e}", 'error')

    async def _send_safe(self, websocket: WebSocket, message: str, retries: int = 2) -> bool:
        """Safely send message with retries"""
        for attempt in range(retries + 1):
            try:
                await websocket.send_text(message)
                return True
            except Exception as e:
                if attempt == retries:
                    safe_log(logger, f"Failed to send message after {retries} attempts: {e}", 'warning')
                    return False
                await asyncio.sleep(0.1 * (attempt + 1))
        return False

    async def broadcast_safe(self, message: str) -> Dict[str, Any]:
        """Broadcast with error handling and statistics"""
        with self._lock:
            connections = self.active_connections.copy()
        
        if not connections:
            return {"success": 0, "failed": 0, "total": 0}
        
        success = 0
        failed = 0
        
        for connection in connections:
            try:
                if await self._send_safe(connection, message):
                    success += 1
                else:
                    failed += 1
                    # Remove failed connection
                    with self._lock:
                        if connection in self.active_connections:
                            self.active_connections.remove(connection)
                            self.connection_stats["active_connections"] = len(self.active_connections)
            except Exception as e:
                safe_log(logger, f"Broadcast error: {e}", 'error')
                failed += 1
                with self._lock:
                    if connection in self.active_connections:
                        self.active_connections.remove(connection)
                        self.connection_stats["active_connections"] = len(self.active_connections)
        
        return {
            "success": success,
            "failed": failed,
            "total": len(connections)
        }

    def get_stats(self) -> Dict[str, Any]:
        """Get connection statistics"""
        return {
            **self.connection_stats,
            "uptime": time.time() - self.connection_stats["start_time"],
            "timestamp": time.time()
        }

# ======================================================
# GLOBAL VARIABLES
# ======================================================

platform = None
manager = SimpleConnectionManager()
startup_time = time.time()
price_update_task = None

# ======================================================
# PRICE UPDATE BACKGROUND TASK
# ======================================================

async def start_price_updates(interval: int = 10):
    """Background task for price updates"""
    safe_log(logger, f"Starting price updates every {interval} seconds", 'info')
    
    while True:
        try:
            if platform and manager.active_connections:
                price_data = platform.get_full_gold_price_data()
                
                # Save to database
                try:
                    db = SessionLocal()
                    price_history = PriceHistory(
                        price_per_gram=price_data["price_per_gram"],
                        price_per_ounce=price_data["price_per_ounce"],
                        change_percent=price_data["change_percent"],
                        change_dollar=price_data["change_dollar"],
                        source=price_data.get("source", "Unknown"),
                        timestamp=datetime.now(timezone.utc)
                    )
                    db.add(price_history)
                    db.commit()
                except Exception as e:
                    safe_log(logger, f"Failed to save price history: {e}", 'error')
                finally:
                    db.close()
                
                # Create update message
                update_message = {
                    "type": "price_update",
                    "data": {
                        "price_per_gram": price_data["price_per_gram"],
                        "price_per_ounce": price_data["price_per_ounce"],
                        "change_percent": price_data["change_percent"],
                        "change_dollar": price_data["change_dollar"],
                        "market_time": price_data.get("market_time", ""),
                        "source": price_data.get("source", ""),
                        "timestamp": time.time()
                    },
                    "timestamp": time.time()
                }
                
                # Broadcast to all connected clients
                result = await manager.broadcast_safe(json.dumps(update_message))
                
                if result["success"] > 0:
                    safe_log(logger, f"📤 Broadcast price update to {result['success']} clients", 'debug')
            
            await asyncio.sleep(interval)
                    
        except Exception as e:
            safe_log(logger, f"Error in price update loop: {e}", 'error')
            await asyncio.sleep(interval)

# ======================================================
# LIFESPAN CONTEXT MANAGER
# ======================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown events"""
    global platform, manager, startup_time, price_update_task
    
    # Startup
    startup_time = time.time()
    safe_log(logger, "🚀 Starting ROLD Platform API v4.1...", 'info')
    
    try:
        # Create demo user first
        db = SessionLocal()
        try:
            auth_service.create_default_user(db)
        finally:
            db.close()
        
        # Initialize platform
        platform = EnhancedRoldPlatform(
            num_users=10,
            threshold_usd_for_conversion=100.0,
            min_vault_weight=1.0,
            use_live_price=True,
        )
        
        # Start WebSocket price updates in background
        price_update_task = asyncio.create_task(start_price_updates(interval=10))
        
        safe_log(logger, "✅ ROLD Platform API v4.1 Started", 'info')
        safe_log(logger, "• Live gold prices: ENABLED", 'info')
        safe_log(logger, "• WebSocket updates: ACTIVE", 'info')
        safe_log(logger, f"• Connected clients: {len(manager.active_connections)} (waiting...)", 'info')
        
        yield
        
    finally:
        # Shutdown
        safe_log(logger, "👋 Shutting down ROLD Platform...", 'info')
        
        # Cancel background task
        if price_update_task:
            price_update_task.cancel()
            try:
                await price_update_task
            except asyncio.CancelledError:
                pass
        
        # Close all WebSocket connections
        for connection in manager.active_connections.copy():
            try:
                await connection.close()
            except:
                pass
        
        safe_log(logger, "✅ ROLD Platform shutdown complete", 'info')

# ======================================================
# FASTAPI APP INITIALIZATION
# ======================================================

app = FastAPI(
    title="ROLD Platform API", 
    version="4.1",
    description="ROLD Gold Investment Platform API with real-time WebSocket updates",
    lifespan=lifespan
)

# ======================================================
# CORS MIDDLEWARE FIX - ADD ALLOWED METHODS FOR FLUTTER
# ======================================================

class HeadMethodMiddleware(BaseHTTPMiddleware):
    """Middleware to handle HEAD requests by converting them to GET"""
    async def dispatch(self, request: Request, call_next):
        if request.method == "HEAD":
            # For HEAD requests, temporarily change to GET and discard response body
            request.scope["method"] = "GET"
            response = await call_next(request)
            # Return empty response for HEAD
            return JSONResponse(content=None, status_code=response.status_code, headers=response.headers)
        return await call_next(request)

# Add HEAD method middleware FIRST
app.add_middleware(HeadMethodMiddleware)

# ======================================================
# WEBSOCKET CORS MIDDLEWARE
# ======================================================

class WebSocketCORSMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        """Middleware to handle CORS for WebSocket connections"""
        response = await call_next(request)
        
        # Add CORS headers for WebSocket requests
        if request.url.path.startswith("/ws/"):
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS, HEAD"
            response.headers["Access-Control-Allow-Headers"] = "*"
            response.headers["Access-Control-Allow-Credentials"] = "true"
        
        return response

# Add WebSocket CORS middleware
app.add_middleware(WebSocketCORSMiddleware)

# ======================================================
# REGULAR CORS MIDDLEWARE - ENHANCED FOR FLUTTER
# ======================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD"],  # Added HEAD
    allow_headers=["*"],
    expose_headers=["*"]
)

# ======================================================
# AUTHENTICATION ENDPOINTS (SIMPLIFIED FOR DEMO)
# ======================================================

@app.post("/auth/login")
async def login(
    username: str,
    password: str,
    db: Session = Depends(get_db)
):
    """Simplified login for demo (no bcrypt)"""
    # For demo purposes, accept any password for demo user
    if username == "demo":
        # Check if user exists
        user = db.query(User).filter(User.username == username).first()
        
        if not user:
            # Create demo user on the fly
            user = User(
                username="demo",
                email="demo@rold.com",
                hashed_password="demo123",  # Plain text for demo ONLY
                full_name="Demo User",
                gold_grams=0.37,
                target_grams=1.0,
                cash_balance=500.0
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        
        # For demo, accept any password for "demo" user
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = auth_service.create_access_token(
            data={"sub": user.username}, 
            expires_delta=access_token_expires
        )
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": user.full_name,
                "gold_grams": user.gold_grams,
                "target_grams": user.target_grams,
                "cash_balance": user.cash_balance
            }
        }
    
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect username or password",
        headers={"WWW-Authenticate": "Bearer"},
    )

# ======================================================
# PUBLIC ENDPOINTS (No authentication required)
# ======================================================

@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "ROLD Platform API v4.1",
        "status": "running",
        "version": "4.1",
        "uptime": time.time() - startup_time,
        "endpoints": {
            "live_price": "/gold/current-price",
            "historical_data": "/gold/historical/{period}",
            "chart_summary": "/gold/chart-summary",
            "recent_prices": "/gold/recent-prices",
            "platform_status": "/platform/status",
            "users": "/users",
            "websocket_test": "/ws-test",
            "websocket_status": "/ws/status",
            "health": "/health",
            "auth_login": "/auth/login",
        },
        "timestamp": time.time()
    }

@app.get("/health")
async def health_check():
    """Health check endpoint for monitoring"""
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "version": "4.1",
        "platform_initialized": platform is not None,
        "websocket_connections": len(manager.active_connections),
        "uptime": time.time() - startup_time,
        "database": "connected"
    }

@app.get("/gold/current-price")
async def get_current_gold_price():
    """Get current gold price (live or simulated) with daily change"""
    if not platform:
        raise HTTPException(status_code=503, detail="Platform not initialized")
    
    try:
        price_data = platform.get_full_gold_price_data()
        if not price_data:
            raise HTTPException(status_code=500, detail="Failed to fetch gold price")
        
        # Add formatting for display
        is_positive = price_data.get("change_dollar", 0) >= 0
        price_data.update({
            "display": {
                "change_color": "green" if is_positive else "red",
                "change_icon": "▲" if is_positive else "▼",
                "change_text": f"{'▲' if is_positive else '▼'} ${abs(price_data.get('change_dollar', 0)):.2f} ({abs(price_data.get('change_percent', 0)):.2f}%)",
                "formatted_price": f"${price_data.get('price_per_gram', 0):.2f}",
                "formatted_ounce": f"${price_data.get('price_per_ounce', 0):.2f}"
            }
        })
        
        return price_data
        
    except Exception as e:
        safe_log(logger, f"Error fetching gold price: {e}", 'error')
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/gold/historical/{period}")
async def get_historical_gold_price(period: str = "1d"):
    """Get historical gold price data"""
    if not platform:
        raise HTTPException(status_code=503, detail="Platform not initialized")
    
    try:
        periods = {
            "1d": 24, "7d": 168, "30d": 720, "90d": 2160
        }
        hours = periods.get(period, 24)
        
        # Get historical data from database
        db = SessionLocal()
        try:
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)  # FIXED HERE
            history = db.query(PriceHistory).filter(
                PriceHistory.timestamp >= cutoff_time
            ).order_by(PriceHistory.timestamp).all()
            
            formatted_data = []
            for record in history:
                formatted_data.append({
                    "timestamp": record.timestamp.isoformat(),
                    "price_per_gram": record.price_per_gram,
                    "price_per_ounce": record.price_per_ounce,
                    "change_percent": record.change_percent,
                    "change_dollar": record.change_dollar,
                    "source": record.source
                })
            
            return {
                "period": period,
                "data_points": len(formatted_data),
                "data": formatted_data,
                "current_price": platform.get_full_gold_price_data() if platform else None
            }
        finally:
            db.close()
            
    except Exception as e:
        safe_log(logger, f"Error fetching historical data: {e}", 'error')
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/gold/recent-prices")
async def get_recent_prices(limit: int = 20):
    """Get recent gold price entries"""
    try:
        db = SessionLocal()
        try:
            history = db.query(PriceHistory).order_by(
                PriceHistory.timestamp.desc()
            ).limit(limit).all()
            
            formatted_data = []
            for record in history:
                formatted_data.append({
                    "timestamp": record.timestamp.isoformat(),
                    "price_per_gram": record.price_per_gram,
                    "price_per_ounce": record.price_per_ounce,
                    "change_percent": record.change_percent,
                    "change_dollar": record.change_dollar,
                    "source": record.source
                })
            
            return {
                "count": len(formatted_data),
                "data": formatted_data
            }
        finally:
            db.close()
            
    except Exception as e:
        safe_log(logger, f"Error fetching recent prices: {e}", 'error')
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/gold/chart-summary")
async def get_chart_summary():
    """Get summary data for charts"""
    if not platform:
        raise HTTPException(status_code=503, detail="Platform not initialized")
    
    try:
        current_price = platform.get_full_gold_price_data()
        
        # Get 24-hour high/low
        db = SessionLocal()
        try:
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=24)  # FIXED HERE
            history = db.query(PriceHistory).filter(
                PriceHistory.timestamp >= cutoff_time
            ).all()
            
            if history:
                prices = [h.price_per_gram for h in history]
                high = max(prices)
                low = min(prices)
                avg = sum(prices) / len(prices)
            else:
                high = current_price["price_per_gram"]
                low = current_price["price_per_gram"]
                avg = current_price["price_per_gram"]
        finally:
            db.close()
        
        return {
            "current": current_price,
            "summary": {
                "high_24h": high,
                "low_24h": low,
                "avg_24h": avg,
                "volume_24h": None,
                "market_cap": None
            },
            "timestamp": time.time()
        }
        
    except Exception as e:
        safe_log(logger, f"Error fetching chart summary: {e}", 'error')
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/platform/status")
async def get_platform_status():
    """Get platform status and statistics"""
    if not platform:
        raise HTTPException(status_code=503, detail="Platform not initialized")
    
    try:
        # Get basic platform status
        status_data = {
            "platform_initialized": True,
            "use_live_price": platform.use_live_price if hasattr(platform, 'use_live_price') else False,
            "user_count": platform.user_count if hasattr(platform, 'user_count') else 0,
            "vault_gold_grams": platform.vault_gold_grams if hasattr(platform, 'vault_gold_grams') else 0.0,
            "price_history_count": len(platform.price_history) if hasattr(platform, 'price_history') else 0,
            "timestamp": time.time()
        }
        
        # Add additional metrics
        status_data.update({
            "api_uptime": time.time() - startup_time,
            "websocket_connections": len(manager.active_connections),
            "websocket_stats": manager.get_stats(),
            "database": {
                "users_count": SessionLocal().query(User).count(),
                "transactions_count": SessionLocal().query(Transaction).count(),
                "price_history_count": SessionLocal().query(PriceHistory).count()
            },
            "server_time": datetime.now(timezone.utc).isoformat()  # FIXED HERE
        })
        
        return status_data
        
    except Exception as e:
        safe_log(logger, f"Error fetching platform status: {e}", 'error')
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/users")
async def get_users(db: Session = Depends(get_db)):
    """Get list of users (simplified)"""
    users = db.query(User).all()
    return {
        "count": len(users),
        "users": [
            {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "gold_grams": user.gold_grams,
                "cash_balance": user.cash_balance,
                "created_at": user.created_at.isoformat()
            }
            for user in users
        ]
    }

# ======================================================
# WEBSOCKET ENDPOINTS - FIXED WITH BETTER ERROR HANDLING
# ======================================================

@app.websocket("/ws/gold-price")
async def websocket_gold_price(websocket: WebSocket):
    """WebSocket endpoint for real-time gold price updates"""
    # ACCEPT THE CONNECTION FIRST - this fixes the 403 error
    await websocket.accept()
    
    # Connect to manager
    await manager.connect(websocket)
    
    try:
        while True:
            try:
                # Wait for client messages with timeout
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                
                # Handle client commands
                try:
                    message = json.loads(data)
                    if message.get("type") == "ping":
                        await websocket.send_text(json.dumps({
                            "type": "pong",
                            "timestamp": time.time()
                        }))
                    elif message.get("type") == "subscribe":
                        subscriptions = message.get("subscriptions", ["price"])
                        await websocket.send_text(json.dumps({
                            "type": "subscribed",
                            "subscriptions": subscriptions,
                            "timestamp": time.time()
                        }))
                except json.JSONDecodeError:
                    pass  # Ignore non-JSON messages
                    
            except asyncio.TimeoutError:
                # Send ping to keep connection alive
                try:
                    await websocket.send_text(json.dumps({
                        "type": "ping",
                        "timestamp": time.time()
                    }))
                except:
                    break  # Connection is dead
            except WebSocketDisconnect:
                break  # Client disconnected
            except Exception as e:
                safe_log(logger, f"Error receiving WebSocket data: {e}", 'error')
                break
                
    except WebSocketDisconnect:
        # Remove from connection manager
        manager.disconnect(websocket)
        safe_log(logger, "WebSocket disconnected normally", 'info')
    except Exception as e:
        safe_log(logger, f"WebSocket error: {e}", 'error')
        # Remove from connection manager
        manager.disconnect(websocket)
    finally:
        # Ensure connection is removed
        manager.disconnect(websocket)

@app.get("/ws-test")
async def websocket_test():
    """Simple HTML page to test WebSocket connections"""
    html_content = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>ROLD Gold Price WebSocket Test</title>
        <style>
            body { font-family: Arial, sans-serif; padding: 20px; background: #0f0f0f; color: white; }
            #status { padding: 10px; margin: 10px 0; border-radius: 5px; }
            .connected { background: #2e7d32; }
            .disconnected { background: #c62828; }
            #price { font-size: 48px; margin: 20px 0; color: #ffd700; }
            .positive { color: #4caf50; }
            .negative { color: #f44336; }
            .container { max-width: 600px; margin: 0 auto; }
            .log { background: #1a1a1a; padding: 10px; border-radius: 5px; max-height: 200px; overflow-y: auto; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>ROLD Gold Price WebSocket Test</h1>
            <div id="status" class="disconnected">🔴 Disconnected</div>
            <div id="price">--.--</div>
            <div id="details"></div>
            <div class="log" id="log"></div>
            <button onclick="connectWebSocket()">Connect</button>
            <button onclick="disconnectWebSocket()">Disconnect</button>
        </div>
        
        <script>
            let ws = null;
            const log = document.getElementById('log');
            const status = document.getElementById('status');
            const priceEl = document.getElementById('price');
            const detailsEl = document.getElementById('details');
            
            function addLog(message) {
                const entry = document.createElement('div');
                entry.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;
                log.appendChild(entry);
                log.scrollTop = log.scrollHeight;
            }
            
            function connectWebSocket() {
                if (ws && ws.readyState === WebSocket.OPEN) return;
                
                const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
                const wsUrl = `${protocol}//${window.location.host}/ws/gold-price`;
                
                ws = new WebSocket(wsUrl);
                
                ws.onopen = () => {
                    status.textContent = '🟢 Connected';
                    status.className = 'status connected';
                    addLog('Connected to WebSocket server');
                    
                    // Send subscription message
                    ws.send(JSON.stringify({
                        type: 'subscribe',
                        subscriptions: ['price']
                    }));
                };
                
                ws.onmessage = (event) => {
                    try {
                        const data = JSON.parse(event.data);
                        
                        if (data.type === 'price_update') {
                            const priceData = data.data;
                            const isPositive = priceData.change_dollar >= 0;
                            
                            priceEl.innerHTML = `
                                $${priceData.price_per_gram.toFixed(2)}
                                <span class="${isPositive ? 'positive' : 'negative'}" style="font-size: 24px">
                                    ${isPositive ? '▲' : '▼'} ${Math.abs(priceData.change_percent).toFixed(2)}%
                                </span>
                            `;
                            
                            detailsEl.innerHTML = `
                                <div>Ounce: $${priceData.price_per_ounce.toFixed(2)}</div>
                                <div>Change: $${priceData.change_dollar.toFixed(2)}</div>
                                <div>Time: ${priceData.market_time}</div>
                                <div>Source: ${priceData.source}</div>
                            `;
                            
                            addLog(`Price update: $${priceData.price_per_gram.toFixed(2)} (${isPositive ? '+' : ''}${priceData.change_percent.toFixed(2)}%)`);
                        } else if (data.type === 'pong') {
                            addLog('Received pong');
                        } else if (data.type === 'subscribed') {
                            addLog(`Subscribed to: ${data.subscriptions.join(', ')}`);
                        }
                    } catch (e) {
                        addLog(`Error parsing message: ${e}`);
                    }
                };
                
                ws.onclose = () => {
                    status.textContent = '🔴 Disconnected';
                    status.className = 'status disconnected';
                    addLog('Disconnected from WebSocket server');
                };
                
                ws.onerror = (error) => {
                    addLog(`WebSocket error: ${error}`);
                };
            }
            
            function disconnectWebSocket() {
                if (ws) {
                    ws.close();
                    ws = null;
                }
            }
            
            // Auto-connect on page load
            connectWebSocket();
            
            // Keep connection alive with pings
            setInterval(() => {
                if (ws && ws.readyState === WebSocket.OPEN) {
                    ws.send(JSON.stringify({ type: 'ping' }));
                }
            }, 30000);
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)

@app.get("/ws/status")
async def get_websocket_status():
    """Get WebSocket connection status"""
    return manager.get_stats()

# ======================================================
# FALLBACK ENDPOINTS FOR FLUTTER COMPATIBILITY
# ======================================================

@app.head("/gold/current-price")
async def head_current_gold_price():
    """Handle HEAD requests for /gold/current-price"""
    return JSONResponse(content=None, status_code=200)

@app.get("/analytics/dashboard")
async def analytics_dashboard():
    """Analytics dashboard endpoint for Flutter compatibility"""
    return {
        "status": "analytics_endpoint",
        "message": "Analytics dashboard endpoint is not yet implemented",
        "timestamp": time.time()
    }

@app.head("/analytics/dashboard")
async def head_analytics_dashboard():
    """Handle HEAD requests for /analytics/dashboard"""
    return JSONResponse(content=None, status_code=200)

# ======================================================
# MAIN ENTRY POINT
# ======================================================

if __name__ == "__main__":
    safe_log(logger, "🚀 Starting ROLD Platform API v4.1", 'info')
    safe_log(logger, "WebSocket URL: ws://localhost:8000/ws/gold-price", 'info')
    safe_log(logger, "Test page: http://localhost:8000/ws-test", 'info')
    safe_log(logger, "API Root: http://localhost:8000/", 'info')
    print("Press Ctrl+C to stop")
    
    uvicorn.run(
        app,
        host="0.0.0.0", 
        port=8000, 
        reload=False,
        log_level="info"
    )