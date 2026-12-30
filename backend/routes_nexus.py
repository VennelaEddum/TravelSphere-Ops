from typing import Optional
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from backend.routes_data import get_auth_user
from backend.schemas import ChatRequest, ChatResponse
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

@router.post("/chat", response_model=ChatResponse)
def chat(p: ChatRequest, authorization: Optional[str] = Header(None)):
    user = get_auth_user(authorization)
    selected_branch = p.selectedBranch
    if selected_branch is None:
        selected_branch = p.branch_id
    if selected_branch is None and p.context:
        selected_branch = p.context.get("branch") or p.context.get("branch_name")
    reply, source, count, proposed_action = nexus.chat(
        user,
        p.message,
        branch_id=p.branch_id,
        selected_branch=selected_branch,
        include_metadata=True,
    )
    mode, separator, tool = source.partition(" | ")
    is_gemini = mode == "Gemini Live"
    return ChatResponse(
        reply=reply,
        data_scope=f"NEXUS ({source})",
        authorized_role=user.get("role", ""),
        records_accessed=count,
        is_demo=False,
        agent_source="AI_GENERATED" if is_gemini else "RULE_BASED_FALLBACK",
        tools_used=[tool] if separator and tool else [],
        mode="Gemini Live" if is_gemini else "Rule-Based Fallback",
        proposed_action=proposed_action,
    )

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
def history(
    date: Optional[str] = None,
    q: Optional[str] = None,
    authorization: Optional[str] = Header(None),
):
    return run(authorization, nexus.history, date, q)

@router.delete("/history")
def clear(authorization: Optional[str] = Header(None)):
    return run(authorization, nexus.clear)
