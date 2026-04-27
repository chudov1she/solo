"""SMTP-рассылка дайджестов тендеров после прогона."""

from app.email.dispatch import send_parse_run_digest_if_configured

__all__ = ["send_parse_run_digest_if_configured"]
