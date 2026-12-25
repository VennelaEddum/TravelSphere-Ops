from typing import Optional
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from backend.routes_data import get_auth_user
from backend.services import nexus

router = APIRouter(prefix="/nexus", tags=["Module 6 - NEXUS & TRAVIA"])

class Submit(BaseModel):
    branch_id: int
    agent: str

class Decision(BaseModel):
    approve: bool

def run(authorization, fn, *args):
    user = get_auth_user(authorization)
    try:
        return fn(user, *args)
    except nexus.Denied as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(409, str(e))

@router.get("/overview")
def overview(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.overview)

@router.get("/approvals")
def approvals(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.queue)

@router.post("/approvals")
def submit(p: Submit, authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.submit, p.branch_id, p.agent)

@router.post("/approvals/{approval_id}/decision")
def decide(approval_id: int, p: Decision, authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.decide, approval_id, p.approve)

@router.get("/logs")
def logs(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.logs)

@router.get("/eval")
def evaluate(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.security_eval)

@router.get("/history")
def history(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.history)

@router.delete("/history")
def clear(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.clear)
