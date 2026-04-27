from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps.api_key import require_api_key
from app.schemas.llm import LlmProfileCreate, LlmProfileOut, LlmProfilePatch, LlmTestRequest
from app.services import llm_profile_service
from app.services import llm_client

router = APIRouter(prefix="/llm-profiles", tags=["LLM"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[LlmProfileOut], summary="Профили LLM")
def list_profiles(db: Session = Depends(get_db)) -> list[LlmProfileOut]:
    rows = llm_profile_service.list_profiles(db)
    return [LlmProfileOut.model_validate(llm_profile_service.profile_to_dict(p)) for p in rows]


@router.post("", response_model=LlmProfileOut, summary="Создать профиль")
def create_profile(body: LlmProfileCreate, db: Session = Depends(get_db)) -> LlmProfileOut:
    p = llm_profile_service.create_profile(
        db,
        name=body.name,
        category=body.category,
        system_prompt=body.system_prompt,
        enabled=body.enabled,
        model_override=body.model_override,
    )
    return LlmProfileOut.model_validate(llm_profile_service.profile_to_dict(p))


@router.patch("/{profile_id}", response_model=LlmProfileOut, summary="Обновить профиль")
def patch_profile(profile_id: int, body: LlmProfilePatch, db: Session = Depends(get_db)) -> LlmProfileOut:
    p = llm_profile_service.get_profile(db, profile_id)
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    data = body.model_dump(exclude_unset=True)
    updated = llm_profile_service.patch_profile(db, p, **data)
    return LlmProfileOut.model_validate(llm_profile_service.profile_to_dict(updated))


@router.post("/{profile_id}/test", summary="Тестовый батч классификации")
def test_profile(profile_id: int, body: LlmTestRequest, db: Session = Depends(get_db)) -> dict:
    p = llm_profile_service.get_profile(db, profile_id)
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    names = list(body.names)
    results = llm_client.classify_batch(names, p.system_prompt, model=p.model_override)
    return {"profile_id": profile_id, "names": names, "results": results}
