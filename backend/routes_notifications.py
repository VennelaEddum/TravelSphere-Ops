from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Header, Query
from backend.routes_data import get_auth_user
from backend.schemas import NotificationCreate
from backend.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications Engine"])

@router.get("")
def list_notifications(
    category: Optional[str] = Query(None),
    unread_only: bool = Query(False),
    limit: int = Query(50),
    offset: int = Query(0),
    authorization: Optional[str] = Header(None)
):
    user = get_auth_user(authorization)
    return NotificationService.list_notifications(
        user_claims=user,
        category=category,
        unread_only=unread_only,
        limit=limit,
        offset=offset
    )

@router.put("/{notification_id}/read")
def mark_notification_read(notification_id: int, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    NotificationService.mark_as_read(notification_id, user)
    return {"success": True, "message": "Notification marked as read."}

@router.post("/mark-all-read")
def mark_all_read(authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    affected = NotificationService.mark_all_as_read(user)
    return {"success": True, "message": f"{affected} notification(s) marked as read.", "count": affected}

@router.post("", status_code=status.HTTP_201_CREATED)
def create_notification(payload: NotificationCreate, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    branch_id = payload.branchId or user.get("branchId")
    franchise_id = payload.franchiseId or user.get("franchiseId")

    res = NotificationService.create_notification(
        title=payload.title,
        message=payload.message,
        category=payload.category or "System",
        priority=payload.priority or "Info",
        target_role=payload.targetRole or "All",
        branch_id=branch_id,
        franchise_id=franchise_id,
        action_route=payload.actionRoute
    )
    return {"success": True, "notification_id": res.get("notification_id"), "message": "Notification dispatched."}
