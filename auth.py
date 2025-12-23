from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import secrets

# Security configuration
SECRET_KEY = secrets.token_urlsafe(32)  # Generate a secure key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

class AuthService:
    def __init__(self):
        # Simple user database (in production, use a real database)
        self.users_db = {
            "demo@rold.com": {
                "username": "demo",
                "email": "demo@rold.com",
                "full_name": "Demo User",
                "hashed_password": pwd_context.hash("demo123"),
                "disabled": False,
                "gold_grams": 0.37,
                "target_grams": 1.0,
                "created_at": datetime.utcnow()
            }
        }

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return pwd_context.verify(plain_password, hashed_password)

    def get_user(self, username: str):
        if username in self.users_db:
            return self.users_db[username]
        return None

    def create_access_token(self, data: dict, expires_delta: Optional[timedelta] = None):
        to_encode = data.copy()
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=15)
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
        return encoded_jwt

    async def get_current_user(self, credentials: HTTPAuthorizationCredentials = Depends(security)):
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
        
        user = self.get_user(username)
        if user is None:
            raise credentials_exception
        return user

    async def get_current_active_user(self, current_user = Depends(get_current_user)):
        if current_user.get("disabled"):
            raise HTTPException(status_code=400, detail="Inactive user")
        return current_user

# Add to requirements.txt:
# python-jose[cryptography]==3.3.0
# passlib[bcrypt]==1.7.4