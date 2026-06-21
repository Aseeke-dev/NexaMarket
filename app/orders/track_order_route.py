from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, status, Depends
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.auth.model import User
from .utils import manager
from app.auth.utils import verify_access_token

router = APIRouter(prefix='/track-order', tags=["TrackOrder"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.websocket("/ws/track/{user_id}")
async def websocket_endpoint(
    websocket: WebSocket, 
    user_id: int,
    token: str = Query(..., description="JWT access token passed as a query param"),
    db: Session = Depends(get_db)
):
    await websocket.accept()
    
    try:
        payload = verify_access_token(token) 
        
        token_email = payload.get("sub") 
        
        user = db.query(User).filter(User.email == token_email).first()
        
        if not user or user.id != user_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
            
    except Exception as e:
        print(f"❌ WebSocket Connection Rejected: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await manager.connect(user_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(user_id)