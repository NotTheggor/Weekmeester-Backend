"""
Authentication module voor WeekPlanner
JWT-based authentication met bcrypt password hashing
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Security settings
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-change-this-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # 24 hours

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# HTTP Bearer for JWT
security = HTTPBearer()

class AuthManager:
    """Authentication manager for user login/registration"""
    
    def __init__(self):
        self.pwd_context = pwd_context
        self.secret_key = SECRET_KEY
        self.algorithm = ALGORITHM
        self.token_expire_minutes = ACCESS_TOKEN_EXPIRE_MINUTES
    
    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify password against hash"""
        return self.pwd_context.verify(plain_password, hashed_password)
    
    def get_password_hash(self, password: str) -> str:
        """Hash password"""
        return self.pwd_context.hash(password)
    
    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> Dict[str, Any]:
        """Create JWT access token"""
        to_encode = data.copy()
        
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=self.token_expire_minutes)
        
        to_encode.update({"exp": expire})
        encoded_jwt = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
        
        return {
            "access_token": encoded_jwt,
            "token_type": "bearer",
            "expires_at": expire.isoformat(),
            "expires_in": int(expires_delta.total_seconds() if expires_delta else self.token_expire_minutes * 60)
        }
    
    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify JWT token and return payload"""
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            email: str = payload.get("sub")
            if email is None:
                return None
            return payload
        except JWTError:
            return None
    
    def create_user(self, db: Session, user_data: Dict[str, Any]):
        """Create new user"""
        from models_postgresql import Gebruiker
        
        # Check if user already exists
        existing_user = db.query(Gebruiker).filter(Gebruiker.email == user_data["email"]).first()
        if existing_user:
            raise ValueError("Email already registered")
        
        # Validate password
        if len(user_data["password"]) < 6:
            raise ValueError("Password must be at least 6 characters long")
        
        # Create user
        hashed_password = self.get_password_hash(user_data["password"])
        user = Gebruiker(
            email=user_data["email"],
            wachtwoord_hash=hashed_password,
            voornaam=user_data.get("voornaam"),
            achternaam=user_data.get("achternaam")
        )
        
        db.add(user)
        db.commit()
        db.refresh(user)
        
        return user
    
    def authenticate_user(self, db: Session, email: str, password: str) -> Dict[str, Any]:
        """Authenticate user and return token"""
        from models_postgresql import Gebruiker
        
        # Find user
        user = db.query(Gebruiker).filter(Gebruiker.email == email).first()
        if not user:
            raise ValueError("Invalid email or password")
        
        # Verify password
        if not self.verify_password(password, user.wachtwoord_hash):
            raise ValueError("Invalid email or password")
        
        # Check if user is active
        if not user.is_active:
            raise ValueError("Account is disabled")
        
        # Update last login
        user.last_login = datetime.utcnow()
        db.commit()
        
        # Create token
        access_token = self.create_access_token(
            data={"sub": user.email, "user_id": user.id}
        )
        
        return {
            **access_token,
            "user": {
                "id": user.id,
                "email": user.email,
                "voornaam": user.voornaam,
                "achternaam": user.achternaam,
                "full_name": user.full_name
            }
        }
    
    def get_user_by_email(self, db: Session, email: str):
        """Get user by email"""
        from models_postgresql import Gebruiker
        return db.query(Gebruiker).filter(Gebruiker.email == email).first()

# Dependency functions for FastAPI
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(lambda: next(get_db()))
):
    """FastAPI dependency to get current authenticated user"""
    from database_postgresql import get_db
    from models_postgresql import Gebruiker
    
    # Get token from Authorization header
    token = credentials.credentials
    
    # Verify token
    auth_manager = AuthManager()
    payload = auth_manager.verify_token(token)
    
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Get user from database
    email = payload.get("sub")
    if email is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = db.query(Gebruiker).filter(Gebruiker.email == email).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive user",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return user

async def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(lambda: next(get_db()))
):
    """FastAPI dependency to get current user if authenticated, None otherwise"""
    if not credentials:
        return None
    
    try:
        return await get_current_user(credentials, db)
    except HTTPException:
        return None

def require_admin(current_user = Depends(get_current_user)):
    """Dependency that requires admin privileges"""
    # Note: In a real application, you'd check for admin role
    # For now, we'll just check if user exists
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required"
        )
    return current_user

def create_default_admin_user(db: Session) -> Optional[Any]:
    """Create default admin user if none exists"""
    from models_postgresql import Gebruiker
    
    # Check if any users exist
    user_count = db.query(Gebruiker).count()
    if user_count > 0:
        return None
    
    # Create default admin
    auth_manager = AuthManager()
    try:
        admin_user = auth_manager.create_user(db, {
            "email": "admin@weekmenu.nl",
            "password": "admin123",
            "voornaam": "Admin",
            "achternaam": "User"
        })
        
        print(f"✅ Created default admin user: {admin_user.email}")
        return admin_user
    except Exception as e:
        print(f"❌ Failed to create default admin user: {e}")
        return None

# Password validation functions
def validate_password(password: str) -> bool:
    """Validate password strength"""
    if len(password) < 6:
        return False
    
    # Add more validation rules as needed
    # - Must contain uppercase letter
    # - Must contain number
    # - Must contain special character
    
    return True

def generate_password_reset_token(email: str) -> str:
    """Generate password reset token"""
    auth_manager = AuthManager()
    data = {
        "sub": email,
        "type": "password_reset"
    }
    token_data = auth_manager.create_access_token(
        data, 
        expires_delta=timedelta(hours=1)  # Reset tokens expire in 1 hour
    )
    return token_data["access_token"]

def verify_password_reset_token(token: str) -> Optional[str]:
    """Verify password reset token and return email"""
    auth_manager = AuthManager()
    payload = auth_manager.verify_token(token)
    
    if not payload or payload.get("type") != "password_reset":
        return None
    
    return payload.get("sub")

# Utility functions
def hash_password(password: str) -> str:
    """Utility function to hash password"""
    return pwd_context.hash(password)

def verify_password_util(plain_password: str, hashed_password: str) -> bool:
    """Utility function to verify password"""
    return pwd_context.verify(plain_password, hashed_password)

if __name__ == "__main__":
    # Test authentication functions
    print("Testing authentication...")
    
    # Test password hashing
    password = "test123"
    hashed = hash_password(password)
    print(f"Hashed password: {hashed}")
    
    verified = verify_password_util(password, hashed)
    print(f"Password verification: {verified}")
    
    # Test token creation
    auth_manager = AuthManager()
    token_data = auth_manager.create_access_token({"sub": "test@example.com"})
    print(f"Token created: {token_data}")
    
    # Test token verification
    payload = auth_manager.verify_token(token_data["access_token"])
    print(f"Token payload: {payload}")
    
    print("✅ Authentication tests completed!")