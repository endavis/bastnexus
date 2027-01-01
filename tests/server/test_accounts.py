"""Setup, signing in and out, and managing users, against a real database."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bastnexus.server.sessions import COOKIE, CSRF_HEADER
from bastnexus.server.settings import Settings

from .conftest import PASSWORD, connect

Browser = Callable[[], TestClient]


def sign_in(client: TestClient, username: str = "Eric", password: str = PASSWORD) -> int:
    body = {"username": username, "password": password}
    return client.post("/api/v1/auth/login", json=body).status_code


def who(client: TestClient) -> str | None:
    user = client.get("/api/v1/auth/session").json()["user"]
    return user["username"] if user else None


def add(client: TestClient, username: str = "sam", role: str = "member") -> dict[str, Any]:
    body = {"username": username, "password": PASSWORD, "role": role}
    response = client.post("/api/v1/users", json=body)
    assert response.status_code == 201, response.text
    user: dict[str, Any] = response.json()
    return user


class TestSetup:
    def test_makes_an_admin_and_signs_them_in(self, server: TestClient) -> None:
        before = server.get("/api/v1/auth/session").json()
        assert before == {"user": None, "setup_required": True}

        code = server.app.state.setup_code  # type: ignore[attr-defined]
        body = {"code": f" {code.upper()} ", "username": "Eric", "password": PASSWORD}
        response = server.post("/api/v1/auth/setup", json=body)

        assert response.status_code == 201
        assert response.json()["role"] == "admin"
        after = server.get("/api/v1/auth/session").json()
        assert after["user"]["username"] == "Eric"
        assert after["setup_required"] is False

    def test_needs_the_code(self, server: TestClient) -> None:
        body = {"code": "0000-0000-000é", "username": "Eric", "password": PASSWORD}

        assert server.post("/api/v1/auth/setup", json=body).status_code == 403
        assert server.get("/api/v1/auth/session").json()["setup_required"] is True

    def test_works_once(self, admin: TestClient) -> None:
        body = {"code": "", "username": "eve", "password": PASSWORD}

        assert admin.post("/api/v1/auth/setup", json=body).status_code == 409

    def test_the_database_decides_when_another_server_was_faster(self, admin: TestClient) -> None:
        admin.app.state.setup_code = "left-over"  # type: ignore[attr-defined]
        body = {"code": "left-over", "username": "eve", "password": PASSWORD}

        assert admin.post("/api/v1/auth/setup", json=body).status_code == 409

    def test_the_log_shows_the_code(
        self, caplog: pytest.LogCaptureFixture, request: pytest.FixtureRequest
    ) -> None:
        with caplog.at_level(logging.WARNING):
            server: TestClient = request.getfixturevalue("server")
        code = server.app.state.setup_code  # type: ignore[attr-defined]

        assert re.fullmatch(r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}", code)
        assert code in caplog.text


class TestSigningIn:
    def test_in_and_out(self, admin: TestClient, browser: Browser) -> None:
        other = browser()
        assert who(other) is None
        assert sign_in(other, "ERIC") == 200
        assert who(other) == "Eric"
        token = other.cookies[COOKIE]

        assert other.post("/api/v1/auth/logout").status_code == 204
        assert COOKIE not in other.cookies
        other.cookies.set(COOKIE, token)
        assert who(other) is None, "the old cookie must stop working too"
        assert who(admin) == "Eric", "other browsers stay signed in"

    @pytest.mark.parametrize(
        ("username", "password"),
        [("Eric", "wrong"), ("nobody", PASSWORD), ("Eric\0", PASSWORD), ("Eric", "")],
    )
    def test_wrong_details_all_look_the_same(
        self, admin: TestClient, username: str, password: str
    ) -> None:
        response = admin.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        )

        assert response.status_code == 401
        assert response.json() == {"detail": "Wrong username or password"}

    def test_too_many_attempts_are_refused(self, admin: TestClient, browser: Browser) -> None:
        other = browser()
        assert [sign_in(other, password="wrong") for _ in range(10)] == [401] * 10

        assert sign_in(other) == 429
        assert who(admin) == "Eric", "people already signed in are not affected"

    def test_signing_in_resets_the_count(self, admin: TestClient, browser: Browser) -> None:
        other = browser()
        for _ in range(2):
            assert [sign_in(other, password="wrong") for _ in range(6)] == [401] * 6
            assert sign_in(other) == 200

    def test_cookie(self, admin: TestClient) -> None:
        body = {"username": "Eric", "password": PASSWORD}
        plain = admin.post("/api/v1/auth/login", json=body).headers["set-cookie"]
        secure = admin.post(
            "/api/v1/auth/login", json=body, headers={"X-Forwarded-Proto": "https"}
        ).headers["set-cookie"]

        assert "HttpOnly" in plain
        assert "SameSite=lax" in plain
        assert "Secure" not in plain, "browsers drop a Secure cookie sent over plain HTTP"
        assert "Secure" in secure

    def test_secrets_are_stored_as_hashes(
        self, admin: TestClient, empty_database: Settings
    ) -> None:
        """Nothing in the tables can be used to sign in."""
        token = admin.cookies[COOKIE]
        with connect(empty_database) as connection:
            users = str(connection.execute("SELECT * FROM users").fetchall())
            sessions = str(connection.execute("SELECT * FROM sessions").fetchall())

        assert "$argon2id$" in users
        assert PASSWORD not in users
        assert token not in sessions


class TestSessionLifetime:
    @staticmethod
    def _expire_in(empty_database: Settings, left: timedelta) -> None:
        with connect(empty_database) as connection:
            connection.execute("UPDATE sessions SET expires_at = now() + %s", [left])

    @staticmethod
    def _days_left(empty_database: Settings) -> list[int]:
        with connect(empty_database) as connection:
            rows = connection.execute("SELECT expires_at - now() FROM sessions").fetchall()
        return [round(left / timedelta(days=1)) for (left,) in rows]

    def test_use_extends_it(self, admin: TestClient, empty_database: Settings) -> None:
        self._expire_in(empty_database, timedelta(days=3))

        response = admin.get("/api/v1/auth/session")

        assert self._days_left(empty_database) == [30]
        assert COOKIE in response.headers["set-cookie"]

    def test_a_fresh_one_is_left_alone(self, admin: TestClient) -> None:
        assert "set-cookie" not in admin.get("/api/v1/auth/session").headers

    def test_an_expired_one_ends_and_is_cleaned_up(
        self, admin: TestClient, empty_database: Settings
    ) -> None:
        self._expire_in(empty_database, timedelta(seconds=-1))

        assert who(admin) is None
        assert admin.get("/api/v1/users").status_code == 401
        assert sign_in(admin) == 200
        assert self._days_left(empty_database) == [30]


class TestOwnPassword:
    def _change(self, client: TestClient, current: str, new: str) -> int:
        body = {"current_password": current, "new_password": new}
        return client.put("/api/v1/auth/password", json=body).status_code

    def test_change_signs_out_other_browsers(self, admin: TestClient, browser: Browser) -> None:
        other = browser()
        sign_in(other)

        assert self._change(admin, PASSWORD, "a whole new one") == 204

        assert who(admin) == "Eric"
        assert who(other) is None
        assert sign_in(other) == 401
        assert sign_in(other, password="a whole new one") == 200

    def test_needs_the_current_one(self, admin: TestClient) -> None:
        assert self._change(admin, "wrong", "a whole new one") == 403
        assert self._change(admin, PASSWORD, "too short") == 422

    def test_guessing_the_current_one_is_limited(self, admin: TestClient) -> None:
        for _ in range(10):
            self._change(admin, "wrong", "a whole new one")

        assert self._change(admin, PASSWORD, "a whole new one") == 429

    def test_needs_sign_in(self, admin: TestClient, browser: Browser) -> None:
        assert self._change(browser(), PASSWORD, "a whole new one") == 401


class TestUsers:
    def test_add_and_list(self, admin: TestClient, browser: Browser) -> None:
        add(admin, "sam")
        add(admin, "Alex", "admin")

        listed = admin.get("/api/v1/users").json()
        assert [(user["username"], user["role"]) for user in listed] == [
            ("Alex", "admin"),
            ("Eric", "admin"),
            ("sam", "member"),
        ]
        assert "password" not in str(listed)
        assert sign_in(browser(), "sam") == 200

    @pytest.mark.parametrize("username", ["eric", "ERIC"])
    def test_names_are_unique(self, admin: TestClient, username: str) -> None:
        body = {"username": username, "password": PASSWORD}

        assert admin.post("/api/v1/users", json=body).status_code == 409

    @pytest.mark.parametrize(
        ("username", "password"),
        [
            ("", PASSWORD),
            ("a b", PASSWORD),
            ("x" * 33, PASSWORD),
            ("sam\n", PASSWORD),
            ("sam", "x" * 9),
        ],
    )
    def test_bad_names_and_passwords(self, admin: TestClient, username: str, password: str) -> None:
        body = {"username": username, "password": password}

        assert admin.post("/api/v1/users", json=body).status_code == 422

    def test_only_admins(self, admin: TestClient, browser: Browser) -> None:
        sam = add(admin)
        member, stranger = browser(), browser()
        sign_in(member, "sam")
        calls: list[tuple[str, str, dict[str, str] | None]] = [
            ("GET", "/api/v1/users", None),
            ("POST", "/api/v1/users", {"username": "eve", "password": PASSWORD, "role": "admin"}),
            ("PATCH", f"/api/v1/users/{sam['id']}", {"role": "admin"}),
            ("DELETE", f"/api/v1/users/{sam['id']}", None),
        ]

        for method, path, body in calls:
            assert member.request(method, path, json=body).status_code == 403
            assert stranger.request(method, path, json=body).status_code == 401
        assert len(admin.get("/api/v1/users").json()) == 2

    def test_a_new_role_counts_at_once(self, admin: TestClient, browser: Browser) -> None:
        sam = add(admin)
        other = browser()
        sign_in(other, "sam")

        assert admin.patch(f"/api/v1/users/{sam['id']}", json={"role": "admin"}).status_code == 200
        assert other.get("/api/v1/users").status_code == 200
        assert admin.patch(f"/api/v1/users/{sam['id']}", json={"role": "member"}).status_code == 200
        assert other.get("/api/v1/users").status_code == 403

    def test_a_new_password_signs_them_out(self, admin: TestClient, browser: Browser) -> None:
        sam = add(admin)
        other = browser()
        sign_in(other, "sam")

        body = {"password": "chosen by the admin"}
        assert admin.patch(f"/api/v1/users/{sam['id']}", json=body).json()["role"] == "member"

        assert who(other) is None
        assert sign_in(other, "sam", "chosen by the admin") == 200

    def test_delete_signs_them_out(self, admin: TestClient, browser: Browser) -> None:
        sam = add(admin)
        other = browser()
        sign_in(other, "sam")

        assert admin.delete(f"/api/v1/users/{sam['id']}").status_code == 204

        assert who(other) is None
        assert sign_in(other, "sam") == 401
        assert admin.delete(f"/api/v1/users/{sam['id']}").status_code == 404

    def test_the_last_admin_stays(self, admin: TestClient) -> None:
        eric = admin.get("/api/v1/auth/session").json()["user"]["id"]
        add(admin)

        assert admin.patch(f"/api/v1/users/{eric}", json={"role": "member"}).status_code == 409
        assert admin.delete(f"/api/v1/users/{eric}").status_code == 409

        add(admin, "alex", "admin")
        assert admin.delete(f"/api/v1/users/{eric}").status_code == 204


def test_changes_need_our_header(admin: TestClient) -> None:
    """Another website can send the cookie, but not the header."""
    del admin.headers[CSRF_HEADER]

    assert admin.get("/api/v1/auth/session").json()["user"]["username"] == "Eric"
    assert admin.post("/api/v1/auth/logout").status_code == 403
    assert who(admin) == "Eric"
