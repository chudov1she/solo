from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["Служебное"])


@router.get("/ping", summary="Проверка доступности")
def ping() -> dict[str, str]:
    return {"message": "pong"}
