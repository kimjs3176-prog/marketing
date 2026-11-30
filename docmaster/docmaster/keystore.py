"""Claude API 키 보관: 운영체제의 안전한 저장소(Windows 자격 증명 관리자 등)에 둔다.

안전한 저장소가 없는 PC에서만 설정 파일(config.json)에 저장하고, 그 사실을 화면에 알린다.
예전 버전이 config.json 에 평문으로 저장한 키는 저장소가 있으면 옮기고 파일에서 지운다.
"""
from __future__ import annotations

import os
import sys

SERVICE = "문서의달인"
ACCOUNT = "anthropic_api_key"


def _store():
    """쓸 수 있는 keyring 모듈, 없으면 None."""
    try:
        import keyring
        from keyring.errors import KeyringError
    except ImportError:
        return None
    try:
        backend = keyring.get_keyring()
        name = type(backend).__module__ + "." + type(backend).__name__
        if "fail" in name or "null" in name.lower() or getattr(backend, "priority", 1) <= 0:
            return None
        keyring.get_password(SERVICE, "__probe__")
        return keyring
    except (KeyringError, RuntimeError, OSError):
        return None
    except Exception:  # noqa: BLE001 — 백엔드마다 다른 오류
        return None


def store_name() -> str:
    if _store() is None:
        return "설정 파일"
    return "Windows 자격 증명 관리자" if sys.platform == "win32" else "시스템 키 저장소"


def get_api_key(lib=None) -> str | None:
    kr = _store()
    if kr is not None:
        try:
            key = kr.get_password(SERVICE, ACCOUNT)
            if key:
                return key
        except Exception:  # noqa: BLE001
            pass
    if lib is not None and lib.config().get("api_key"):
        return lib.config()["api_key"]
    return os.environ.get("ANTHROPIC_API_KEY") or None


def set_api_key(lib, value: str) -> str:
    """키를 저장하고 저장한 곳의 이름을 돌려준다. 빈 값이면 지운다."""
    value = (value or "").strip()
    kr = _store()
    if kr is not None:
        try:
            if value:
                kr.set_password(SERVICE, ACCOUNT, value)
            else:
                try:
                    kr.delete_password(SERVICE, ACCOUNT)
                except Exception:  # noqa: BLE001 — 없던 키
                    pass
            if "api_key" in lib.config():
                lib.del_config("api_key")
            return store_name()
        except Exception:  # noqa: BLE001
            pass
    lib.set_config(api_key=value)
    return "설정 파일"


def migrate(lib) -> bool:
    """예전 config.json 의 평문 키를 안전한 저장소로 옮긴다. 옮겼으면 True."""
    old = lib.config().get("api_key")
    if not old or _store() is None:
        return False
    return set_api_key(lib, old) != "설정 파일"
