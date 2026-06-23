from fastapi import APIRouter, Depends, status, HTTPException, Request, BackgroundTasks, Query, Response
from sqlalchemy.orm import Session
from app.core.database import SessionLocal, Base
from .model import User
from .model import RefreshToken
from .schema import UserSignUp, UserOut, TokenOut, ForgetPassword, ResetPasswordSubmit, VerifyAccountSubmit
from app.core.logger import logger
from .utils import (
    hash_password,
    authenticate_user,
    create_access_token,
    create_refresh_token,
    get_current_user,
    create_reset_token,
    send_reset_email,
    generate_4_digit_code,
    send_otp_email,
    generate_csrf_token,
)
from fastapi.security import OAuth2PasswordRequestForm
from typing import Annotated
from app.core.config import Settings
from jwt.exceptions import InvalidTokenError
import jwt
from app.core.database import redis_client
from authlib.integrations.starlette_client import OAuth
from fastapi.responses import RedirectResponse
import httpx

router = APIRouter(prefix='/auth', tags=["auth"])
settings = Settings()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post('/singup', status_code=status.HTTP_201_CREATED)
async def userSignUP(user: UserSignUp, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.email == user.email).first()
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists."
        )
    
    user.password = hash_password(user.password)
    new_user = User(**user.model_dump())
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    otp = generate_4_digit_code()

    redis_key = f"otp:{user.email}"
    redis_client.setex(redis_key, 300, otp)

    background_tasks.add_task(send_otp_email, user.email, otp)
    logger.info(f"New signup: {user.email}")
    return {"message": "Registration successful. Check your email for your 4-digit code."}

@router.post('/verify-account', status_code=status.HTTP_200_OK)
async def verify_account(data: VerifyAccountSubmit, db: Session = Depends(get_db)):
    redis_key = f"otp:{data.email}"
    cached_code = redis_client.get(redis_key)

    if not cached_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail= "Verification code has expired or was never requested"
        )
    
    if cached_code != data.code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Verification code"
        )
    
    user = db.query(User).filter(User.email == data.email).first()

    user.is_verified = True
    db.commit()

    redis_client.delete(redis_key)
    logger.info(f"User Verified: {user.email}")

    return {"Message": "Account verified successfully! you can now log in."}


@router.post('/login', status_code=status.HTTP_200_OK)
async def userSignIn(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: Session = Depends(get_db)):
    from fastapi.responses import JSONResponse
    
    user = authenticate_user(db, form_data.username, form_data.password)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email or password"
        )
    
    access_token = create_access_token(data={"sub": user.email})
    refresh_token = create_refresh_token(data={"sub": user.email})

    # Persist refresh token for revocation support
    db_token = RefreshToken(user_id=user.id, token=refresh_token)
    db.add(db_token)
    db.commit()
    
    # Generate CSRF token for use by browsers (non-httponly)
    csrf = generate_csrf_token()

    # Create response and set all cookies
    response = JSONResponse(content={"message": "Login successful"})
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite="lax"
    )
    return response


@router.get('/profile', response_model=UserOut, status_code=status.HTTP_200_OK)
async def get_my_profile(current_user: Annotated[User, Depends(get_current_user)]):
    return current_user

@router.get("/google/login")
async def google_login():
    google_auth_url = (
        f"https://accounts.google.com/o/oauth2/v2/auth"
        f"?client_id={settings.GOOGLE_CLIENT_ID}"
        f"&redirect_uri={settings.GOOGLE_REDIRECT_URI}"
        f"&response_type=code"
        f"&scope=openid email profile"
    )

    return RedirectResponse(google_auth_url)

@router.get("/google/callback")
async def google_callback(response: Response, code: str, db: Session = Depends(get_db)):
    token_url = "https://oauth2.googleapis.com/token"
    token_data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    
    async with httpx.AsyncClient() as client:
        token_response = await client.post(token_url, data=token_data)
    
    if token_response.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to obtain access token from Google")
    
    tokens = token_response.json()
    access_token = tokens.get("access_token")
    
    user_info_url = "https://www.googleapis.com/oauth2/v1/userinfo"
    headers = {"Authorization": f"Bearer {access_token}"}
    
    async with httpx.AsyncClient() as client:
        user_info_response = await client.get(user_info_url, headers=headers)
    
    if user_info_response.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to obtain user info from Google")
    
    user_info = user_info_response.json()
    email = user_info.get("email")
    name = user_info.get("name")
    
    # Check if user exists in the database
    user = db.query(User).filter(User.email == email).first()
    
    # if not user:
    #     # Create new user
    #     user = User(email=email, name=name)
    #     db.add(user)
    #     db.commit()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User doesn't exist"
        )
    
    # Create JWT token for the user
    jwt_token = create_access_token(data={"sub": email})
    response.set_cookie(
        key="access_token",
        value=jwt_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=1800
    )
    
    return {"message": "Login successful"}

@router.post("/logout")
async def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    refresh_token = request.cookies.get("refresh_token")
    if refresh_token:
        token_obj = db.query(RefreshToken).filter(RefreshToken.token == refresh_token).first()
        if token_obj:
            token_obj.revoked = True
            db.commit()

    response.delete_cookie(key="access_token")
    response.delete_cookie(key="refresh_token")
    response.delete_cookie(key="csrf_token")
    return {"message": "Logged out successfully"}

@router.post('/refresh', status_code=status.HTTP_200_OK)
async def refresh_token(response: Response, request: Request, db: Session = Depends(get_db)):
    refresh = request.cookies.get('refresh_token')
    if not refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")

    # verify token exists in DB and not revoked
    db_token = db.query(RefreshToken).filter(RefreshToken.token == refresh, RefreshToken.revoked == False).first()
    if not db_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    payload = None
    try:
        payload = jwt.decode(refresh, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    email = payload.get('sub')
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    access_token = create_access_token(data={"sub": email})
    # issue new access token cookie
    response.set_cookie(key="access_token", value=access_token, httponly=True, secure=settings.COOKIE_SECURE, samesite="lax", max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    return {"message": "Access token refreshed"}

@router.post('/forget_password', status_code=status.HTTP_200_OK)
async def forget_password(email: ForgetPassword, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == email.email).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This email does not exist. Try signing up"
        )
    
    reset_token = create_reset_token(user.email)
    send_reset_email(user.email, reset_token, background_tasks)

    return {"message": "Password reset link has been sent to your Gmail account."}

@router.post('/reset-password')
async def reset_password(new_password:str, token: str = Query(None, description="The reset token sent to your email"), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid token")
    except InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Expired or invalid token")
        
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        
    # Hash and update new password
    n_password = {"password": hash_password(new_password)}
    for key, value in n_password.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return {"message": "Password updated successfully."}