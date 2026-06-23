from fastapi import Depends, HTTPException, status, BackgroundTasks, Request, Header
from sqlalchemy.orm import Session
from typing import Annotated, Optional
from pwdlib import PasswordHash
import jwt
from datetime import datetime, timedelta
from fastapi.security import OAuth2PasswordBearer
from app.core.config import Settings
from app.core.database import SessionLocal
from .model import User
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import secrets
from jose import JWTError
from app.core.database import redis_client

password_hash = PasswordHash.recommended()
setting = Settings()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

base_url = "http://127.0.0.1:8000/docs"
endpoint_anchor = "#/auth/reset_password_auth_reset_password_post"

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password, hashed_password) -> bool:
    return password_hash.verify(password, hashed_password)

def require_csrf_header(x_csrf_token: Optional[str] = Header(None, alias="x-csrf-token")):
    if not x_csrf_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing CSRF token"
        )
    return x_csrf_token


def authenticate_user(db: Session, email_or_username: str, password:str):
    user = db.query(User).filter(User.email == email_or_username).first()

    if not user:
        return False
    
    if not verify_password(password, user.password):
        return False
    
    return user

def generate_4_digit_code() -> str:
    return f"{secrets.randbelow(10000):04d}"

def send_otp_email(email: str, code: str):
    msg = MIMEMultipart()
    msg['From'] = setting.MAIL_USERNAME
    msg['To'] = email
    msg['Subject'] = "Verify Your Account - NexaMarket"
    
    html_content = f"""
    <html>
        <body>
            <h2>Welcome to NexaMarket!</h2>
            <p>Thank you for registering. Please use the following 4-digit code to verify your account:</p>
            <h1 style="font-size: 32px; letter-spacing: 5px; color: #4CAF50;">{code}</h1>
            <p>This code will expire in 5 minutes.</p>
        </body>
    </html>
    """
    msg.attach(MIMEText(html_content, 'html'))
    
    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(setting.MAIL_USERNAME, setting.MAIL_PASSWORD)
            server.send_message(msg)
    except Exception as e:
        print(f"OTP Email Send Error: {e}")

def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Generates a signed JWT access token with an expiration time."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now() + expires_delta
    else:
        expire = datetime.now() + timedelta(minutes=30)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, setting.SECRET_KEY, algorithm=setting.ALGORITHM)
    return encoded_jwt


def create_refresh_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now() + expires_delta
    else:
        expire = datetime.now() + timedelta(days=7)

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, setting.SECRET_KEY, algorithm=setting.ALGORITHM)
    return encoded_jwt


def verify_refresh_token(token: str):
    try:
        payload = jwt.decode(token, setting.SECRET_KEY, algorithms=[setting.ALGORITHM])
        return payload
    except JWTError:
        return None

def verify_access_token(token: str):
    """
    Decodes and verifies a JWT token.
    Returns the decoded payload if valid, otherwise raises an HTTPException.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        # 1. Decode the token using your configured Secret Key and Algorithm
        payload = jwt.decode(token, setting.SECRET_KEY, algorithms=[setting.ALGORITHM])
        
        # 2. Extract identifying data (usually 'sub', 'user_id', or 'email')
        # Check what key you are passing into your 'data' dict when creating tokens!
        user_id: str = payload.get("sub") 
        
        if user_id is None:
            raise credentials_exception
            
        return payload # Returns the whole dict so you can access user_id, roles, etc.
        
    except JWTError:
        # Catches expired tokens (ExpiredSignatureError) and tampered tokens (JWTError)
        raise credentials_exception

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

async def get_current_user(request: Request, db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    token = request.cookies.get("access_token")
    if not token:
        raise credentials_exception
    
    try:
        # Decode the JWT token
        payload = jwt.decode(token, setting.SECRET_KEY, algorithms=[setting.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
        
    # Fetch user from the database
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Error finding user. Pls try again"
        )
    
    return user


def create_reset_token(email: str) -> str:
    expire = datetime.now() + timedelta(minutes=15)
    to_encode = {"sub": email, "exp": expire}
    return jwt.encode(to_encode, setting.SECRET_KEY, algorithm=setting.ALGORITHM)

# 💡 This helper handles the synchronous blocking SMTP connection
def _execute_smtp_send(email: str, html_content: str):
    msg = MIMEMultipart()
    msg['From'] = setting.MAIL_USERNAME
    msg['To'] = email
    msg['Subject'] = "NexaMarket Password Reset Request"
    
    msg.attach(MIMEText(html_content, 'html'))
    
    try:
        # Connect to Gmail's SMTP server
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()  # Upgrade connection to secure TLS
            server.login(setting.MAIL_USERNAME, setting.MAIL_PASSWORD)
            server.send_message(msg)
    except Exception as e:
        # Log the error safely so it doesn't crash your main app execution
        print(f"SMTP Email Send Error: {e}")

# 💡 Your endpoint keeps calling this exact function signature
def send_reset_email(email: str, token: str, background_tasks: BackgroundTasks):
    reset_link = f"{base_url}?token={token}{endpoint_anchor}"
    
    html_content = f"""
    <html>
        <body>
            <p>You requested a password reset. Click the link below to set a new password:</p>
            <p><a href="{reset_link}">{reset_link}</a></p>
            <p>This link expires in 15 minutes.</p>
        </body>
    </html>
    """
    
    # We pass our synchronous helper to background_tasks
    background_tasks.add_task(_execute_smtp_send, email, html_content)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)

def require_vendor(current_user: User = Depends(get_current_user)):
    if current_user.role.value != "vendor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vendor access required"
        )
    return current_user


def require_customer(current_user: User = Depends(get_current_user)):
    if current_user.role.value != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer access required"
        )
    return current_user


def require_admin(current_user: User = Depends(get_current_user)):
    if current_user.role.value != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user