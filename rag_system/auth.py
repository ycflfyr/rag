"""Small dependency-free authentication and role based access control layer."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass


class AuthenticationError(ValueError):
    pass


class AuthorizationError(PermissionError):
    pass


@dataclass(frozen=True)
class Principal:
    username: str
    role: str


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class AuthManager:
    roles = {"viewer", "editor", "admin"}
    rank = {"viewer": 10, "editor": 20, "admin": 30}

    def __init__(self, enabled: bool = False, secret: str = "", users: str = "", ttl: int = 28800):
        self.enabled = enabled
        self.secret = secret.encode("utf-8")
        self.ttl = ttl
        self.users = self._parse_users(users)
        if self.enabled and len(self.secret) < 32:
            raise ValueError("AUTH_SECRET 至少需要 32 个字符。")
        if self.enabled and not self.users:
            raise ValueError("启用认证时必须配置至少一个 AUTH_USERS 账号。")
        if self.ttl <= 0:
            raise ValueError("AUTH_TOKEN_TTL_SECONDS 必须大于 0。")

    @classmethod
    def from_env(cls):
        return cls(
            enabled=os.getenv("AUTH_ENABLED", "false").lower() in {"1", "true", "yes"},
            secret=os.getenv("AUTH_SECRET", ""),
            users=os.getenv("AUTH_USERS", ""),
            ttl=int(os.getenv("AUTH_TOKEN_TTL_SECONDS", "28800")),
        )

    @staticmethod
    def _parse_users(value: str) -> dict[str, tuple[str, str]]:
        users: dict[str, tuple[str, str]] = {}
        for item in value.split(","):
            item = item.strip()
            if not item:
                continue
            parts = item.split(":", 2)
            if len(parts) != 3 or parts[2] not in AuthManager.roles:
                raise ValueError("AUTH_USERS 格式应为 user:password:role，role 为 viewer/editor/admin。")
            users[parts[0]] = (parts[1], parts[2])
        return users

    def authenticate(self, username: str, password: str) -> Principal:
        if not self.enabled:
            return Principal(username or "local", "admin")
        record = self.users.get(username)
        if not record or not hmac.compare_digest(record[0], password):
            raise AuthenticationError("用户名或密码错误。")
        return Principal(username, record[1])

    def issue(self, principal: Principal) -> str:
        payload = {"sub": principal.username, "role": principal.role, "exp": int(time.time()) + self.ttl}
        body = _b64(json.dumps(payload, separators=(",", ":")).encode())
        signature = _b64(hmac.new(self.secret, body.encode(), hashlib.sha256).digest())
        return body + "." + signature

    def verify(self, token: str) -> Principal:
        if not self.enabled:
            return Principal("local", "admin")
        try:
            body, signature = token.split(".", 1)
            expected = _b64(hmac.new(self.secret, body.encode(), hashlib.sha256).digest())
            if not hmac.compare_digest(signature, expected):
                raise AuthenticationError("令牌签名无效。")
            payload = json.loads(_unb64(body))
            if int(payload["exp"]) <= int(time.time()):
                raise AuthenticationError("登录已过期，请重新登录。")
            role = payload["role"]
            if role not in self.roles:
                raise AuthenticationError("令牌角色无效。")
            return Principal(str(payload["sub"]), role)
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise AuthenticationError("登录令牌无效。") from exc

    def require(self, principal: Principal, minimum_role: str) -> None:
        if minimum_role not in self.roles or self.rank[principal.role] < self.rank[minimum_role]:
            raise AuthorizationError("当前账号没有执行该操作的权限。")

