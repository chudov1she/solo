from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.llm_profile import LlmProfile


def list_profiles(db: Session) -> list[LlmProfile]:
    return db.query(LlmProfile).order_by(LlmProfile.id).all()


def get_profile(db: Session, profile_id: int) -> LlmProfile | None:
    return db.get(LlmProfile, profile_id)


def create_profile(
    db: Session,
    *,
    name: str,
    category: str,
    system_prompt: str,
    enabled: bool = True,
    model_override: str | None = None,
) -> LlmProfile:
    p = LlmProfile(
        name=name,
        category=category,
        system_prompt=system_prompt,
        enabled=enabled,
        model_override=model_override,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def patch_profile(db: Session, profile: LlmProfile, **kwargs: Any) -> LlmProfile:
    for k in ("name", "category", "system_prompt", "enabled", "model_override"):
        if k in kwargs:
            setattr(profile, k, kwargs[k])
    db.commit()
    db.refresh(profile)
    return profile


def profile_to_dict(p: LlmProfile) -> dict[str, Any]:
    return {
        "id": p.id,
        "name": p.name,
        "category": p.category,
        "system_prompt": p.system_prompt,
        "enabled": p.enabled,
        "model_override": p.model_override,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }
