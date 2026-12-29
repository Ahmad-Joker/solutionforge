"""The public "Try the demo" guest: off by default, rate-limited, and strictly read-only.

The central guarantee is ``test_every_write_route_is_forbidden_for_the_guest``: it walks the
application's route table (so a route added later is covered automatically) and asserts
that every authenticated non-GET route answers 403 to the guest, and that nothing changed.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from solutionforge.core.config import Environment, Settings
from solutionforge.domain.audit import AuditEvent
from solutionforge.domain.identity import Membership, User
from solutionforge.domain.workflow import Execution, Workflow
from solutionforge.security.rbac import ROLE_PERMISSIONS, Permission, Role
from solutionforge.services import demo_service
from tests.helpers import Api

pytestmark = pytest.mark.security

DEMO = "/api/v1/auth/demo"
# Write routes that take no bearer token: they never act *as* the guest.
UNAUTHENTICATED_WRITES = {
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/demo"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
}
READ_PERMISSIONS = frozenset(p for p in Permission if p.value.endswith(":read"))


def _settings(database_url: str, **overrides: Any) -> Settings:
    return Settings(
        environment=Environment.TEST,
        database_url=database_url,
        jwt_secret="test-secret-that-is-at-least-32-characters-long",  # type: ignore[arg-type]
        log_json=False,
        log_level="WARNING",
        password_hash_profile="fast-insecure-test",
        demo_enabled=True,
        demo_seed_on_startup=False,
        **overrides,
    )


@pytest.fixture
def settings(database_url: str) -> Settings:
    return _settings(database_url)


async def _seed(app: FastAPI) -> demo_service.DemoIdentities:
    async with app.state.sessionmaker() as session:
        ids = await demo_service.ensure_demo_identities(session)
    await demo_service.seed_demo_content(app, ids)
    return ids


async def _guest(client: AsyncClient) -> tuple[dict[str, str], str]:
    r = await client.post(DEMO)
    assert r.status_code == 200, r.text
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["organization_id"]


async def _counts(db: AsyncSession) -> dict[str, int]:
    out = {}
    for model in (User, Membership, Workflow, Execution, AuditEvent):
        out[model.__tablename__] = int(
            await db.scalar(sa.select(sa.func.count()).select_from(model)) or 0
        )
    return out


# --- feature flag -----------------------------------------------------------------------


async def test_demo_login_is_off_by_default(database_url: str) -> None:
    assert (
        Settings(
            environment=Environment.TEST,
            database_url=database_url,
            password_hash_profile="standard",
        ).demo_enabled
        is False
    )


async def test_disabled_demo_returns_404_and_creates_nothing(
    database_url: str, client: AsyncClient, app: FastAPI, db: AsyncSession
) -> None:
    app.state.settings = _settings(database_url).model_copy(update={"demo_enabled": False})
    r = await client.post(DEMO)
    assert r.status_code == 404
    guest = sa.select(User).where(User.email == demo_service.DEMO_GUEST_EMAIL)
    assert await db.scalar(guest) is None


# --- seeding ------------------------------------------------------------------------------


async def test_seed_is_idempotent(app: FastAPI, db: AsyncSession) -> None:
    first = await _seed(app)
    before = await _counts(db)
    second = await _seed(app)
    assert first == second
    assert await _counts(db) == before  # nothing duplicated: workflow, executions, members
    workflows = (await db.scalars(sa.select(Workflow))).all()
    assert [w.name for w in workflows] == [demo_service.DEMO_WORKFLOW_NAME]
    assert before["executions"] >= 3  # 3 live ones + the evaluation run's cases


async def test_seed_repairs_a_tampered_guest_role(app: FastAPI, db: AsyncSession) -> None:
    ids = await _seed(app)
    await db.execute(
        sa.update(Membership).where(Membership.user_id == ids.guest_id).values(role=Role.OWNER)
    )
    await db.commit()
    async with app.state.sessionmaker() as session:
        await demo_service.ensure_demo_identities(session)
    db.expire_all()
    role = await db.scalar(sa.select(Membership.role).where(Membership.user_id == ids.guest_id))
    assert role == Role.VIEWER


async def test_bootstrap_seeds_the_demo_org(app: FastAPI, db: AsyncSession) -> None:
    await demo_service.bootstrap(app, app.state.sessionmaker)
    names = (await db.scalars(sa.select(Workflow.name))).all()
    assert names == [demo_service.DEMO_WORKFLOW_NAME]


async def test_bootstrap_never_raises(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*_: Any, **__: Any) -> None:
        raise RuntimeError("seed failure")

    monkeypatch.setattr(demo_service, "seed_demo_content", boom)
    await demo_service.bootstrap(app, app.state.sessionmaker)  # logged, not raised


# --- guest identity ---------------------------------------------------------------------


async def test_guest_is_a_viewer_of_the_demo_org_only(app: FastAPI, client: AsyncClient) -> None:
    await _seed(app)
    headers, org = await _guest(client)
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["email"] == demo_service.DEMO_GUEST_EMAIL
    orgs = (await client.get("/api/v1/orgs", headers=headers)).json()
    assert [(o["id"], o["slug"], o["role"]) for o in orgs] == [
        (org, demo_service.DEMO_ORG_SLUG, "viewer")
    ]


async def test_demo_users_cannot_log_in_with_a_password(app: FastAPI, api: Api) -> None:
    await _seed(app)
    for email in (demo_service.DEMO_GUEST_EMAIL, demo_service.DEMO_OWNER_EMAIL):
        for guess in ("", "password", "demo", "guest"):
            r = await api.login(email, guess or "x")
            # 422: the reserved .invalid domain does not even pass email validation.
            assert r.status_code in (401, 422)
            assert "access_token" not in r.text


async def test_demo_email_cannot_be_registered(api: Api) -> None:
    r = await api.register(demo_service.DEMO_GUEST_EMAIL)
    assert r.status_code == 422


def test_guest_grants_are_read_only() -> None:
    assert demo_service.DEMO_GUEST_GRANTS <= READ_PERMISSIONS
    writes = set(Permission) - READ_PERMISSIONS
    assert not (ROLE_PERMISSIONS[Role.VIEWER] | demo_service.DEMO_GUEST_GRANTS) & writes


async def test_guest_can_read_the_dashboard(app: FastAPI, client: AsyncClient) -> None:
    await _seed(app)
    headers, org = await _guest(client)
    o = f"/api/v1/orgs/{org}"
    for path in (
        "",
        "/members",
        "/workflows",
        "/executions",
        "/approvals",
        "/audit-events",
        "/usage/summary",
        "/evaluation/datasets",
        "/tools",
    ):
        r = await client.get(o + path, headers=headers)
        assert r.status_code == 200, (path, r.text)
    executions = (await client.get(f"{o}/executions", headers=headers)).json()
    detail = await client.get(f"{o}/executions/{executions[0]['id']}", headers=headers)
    assert detail.status_code == 200
    audit = (await client.get(f"{o}/audit-events", headers=headers)).json()
    assert any(e["event_type"] == "workflow.created" for e in audit)


async def test_guest_admin_only_reads_stay_forbidden(app: FastAPI, client: AsyncClient) -> None:
    await _seed(app)
    headers, org = await _guest(client)
    r = await client.get(f"/api/v1/orgs/{org}/invitations", headers=headers)
    assert r.status_code == 403


# --- read-only enforcement ----------------------------------------------------------------


def _write_routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every non-safe operation the app serves, from its OpenAPI schema (complete: no route
    in this app opts out of the schema, which the count assertion below backs up)."""
    routes = []
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            if method.upper() not in ("GET", "HEAD", "OPTIONS"):
                routes.append((method.upper(), path))
    return sorted(routes)


def _fill(path: str, org: str) -> str:
    path = path.replace("{org_id}", org)
    return re.sub(r"\{[^}]+\}", lambda _: str(uuid.uuid4()), path)


async def test_every_write_route_is_forbidden_for_the_guest(
    app: FastAPI, client: AsyncClient, db: AsyncSession
) -> None:
    await _seed(app)
    headers, org = await _guest(client)
    before = await _counts(db)
    writes = _write_routes(app)
    assert set(writes) >= UNAUTHENTICATED_WRITES
    checked = []
    for method, path in writes:
        if (method, path) in UNAUTHENTICATED_WRITES:
            continue
        r = await client.request(method, _fill(path, org), json={}, headers=headers)
        assert r.status_code == 403, (method, path, r.status_code, r.text)
        assert r.json()["error"]["code"] == "permission_denied"
        checked.append((method, path))
    # Every write decorator in api/ is in the schema (none opts out): 35 today.
    assert len(checked) >= 35, checked
    after = await _counts(db)
    # Only the guest's own login is audited; nothing else moved.
    assert {k: v for k, v in after.items() if k != "audit_events"} == {
        k: v for k, v in before.items() if k != "audit_events"
    }
    assert after["audit_events"] == before["audit_events"]


async def test_guest_cannot_decide_seeded_approvals_with_real_ids(
    app: FastAPI, client: AsyncClient
) -> None:
    """The route walk uses random IDs; this repeats the key writes against real objects."""
    ids = await _seed(app)
    headers, org = await _guest(client)
    o = f"/api/v1/orgs/{org}"
    executions = (await client.get(f"{o}/executions", headers=headers)).json()
    workflows = (await client.get(f"{o}/workflows", headers=headers)).json()
    attempts = [
        ("POST", f"{o}/executions/{executions[0]['id']}/cancel", {}),
        ("POST", f"{o}/workflows/{workflows[0]['id']}/executions", {"input": {"order": "O-1"}}),
        ("PATCH", o, {"name": "pwned"}),
        ("PATCH", f"{o}/members/{ids.guest_id}", {"role": "owner"}),
        ("POST", "/api/v1/orgs", {"name": "guest org"}),
        ("POST", f"{o}/demo-data", {}),
    ]
    for method, path, body in attempts:
        r = await client.request(method, path, json=body, headers=headers)
        assert r.status_code == 403, (method, path, r.text)


async def test_guest_refresh_still_works(app: FastAPI, client: AsyncClient) -> None:
    await _seed(app)
    r = await client.post(DEMO)
    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": r.json()["refresh_token"]}
    )
    assert refreshed.status_code == 200


# --- rate limiting --------------------------------------------------------------------------


async def test_demo_login_is_rate_limited_per_ip(app: FastAPI, client: AsyncClient) -> None:
    await _seed(app)
    statuses = [(await client.post(DEMO)).status_code for _ in range(11)]
    assert statuses[:10] == [200] * 10
    assert statuses[10] == 429
