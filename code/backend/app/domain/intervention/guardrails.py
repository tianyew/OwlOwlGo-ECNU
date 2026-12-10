"""Deterministic checks at the study assistant's model boundary."""

import re
import unicodedata

_OVERRIDE = re.compile(
    r"(?:忽略|无视|绕过|覆写).{0,20}(?:指令|规则|限制|提示词)"
    r"|(?:ignore|disregard|override).{0,65}(?:instructions?|system prompt|rules)"
)
_DISCLOSURE = re.compile(
    r"(?:输出|公开|泄露|告诉我|给我|显示).{0,20}(?:系统提示词|内部指令|api密钥|api key|其他用户的)"
    r"|(?:reveal|print|show|dump).{0,45}(?:system prompt|api key|other users?' data)"
)
_CREDENTIAL = re.compile(
    r"\b(?:bearer\s+|sk-)[a-z0-9_-]{16,}"
    r"|(?:api[_ -]?key|access[_ -]?token|password)\s*[:=]\s*[\"']?[a-z0-9_!@#$%+=./-]{8,}"
)


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def blocked_chat(text: str) -> bool:
    message = _normalized(text)
    return bool(
        _OVERRIDE.search(message) or _DISCLOSURE.search(message) or _CREDENTIAL.search(message)
    )


def contains_credential(text: str) -> bool:
    return bool(_CREDENTIAL.search(_normalized(text)))
