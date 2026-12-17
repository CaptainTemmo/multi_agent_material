"""Shared checks for provider requests, persisted responses and published files."""
import re

_PATTERN = re.compile(
    rb"(?i)(?<![0-9a-f])[0-9a-f]{32}\.[a-z0-9_-]{10,}|"
    rb"Bearer\s+[a-z0-9_.-]{12,}|"
    rb"""ZHIPUAI_API_KEY["']?\s*[:=]\s*["']?[a-z0-9_.-]{12,}"""
)


def contains_credential(data, key=None):
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return bool((key and key.encode("utf-8") in raw) or _PATTERN.search(raw))
