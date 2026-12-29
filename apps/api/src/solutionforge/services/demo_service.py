"""Public "Try the demo": a shared, pre-seeded organization and a read-only guest.

Enabled only by ``SF_DEMO_ENABLED=true``. Visitors get a session for one fixed guest user
that is a VIEWER of one fixed organization; no password exists for either demo user
(their hashes are of random, discarded strings) so the only way in is ``POST /auth/demo``,
which issues tokens server-side.

Read-only is enforced twice:
1. RBAC: the guest's role is VIEWER, which holds only read permissions.
2. A guard in ``api.deps.get_current_user``: any non-safe HTTP method from the guest is
   refused with 403 before the route runs, whatever the RBAC matrix says.

The guest also gets ``DEMO_GUEST_GRANTS`` (audit and usage *reads*) so the audit log and
usage pages can be shown; tests pin that set to read permissions only.
"""

from __future__ import annotations

import json
import os
import secrets
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from solutionforge.core.clock import utcnow
from solutionforge.core.config import Settings
from solutionforge.core.errors import NotFound
from solutionforge.core.logging import get_logger
from solutionforge.domain.audit import AuditEventType
from solutionforge.domain.identity import Membership, Organization, User
from solutionforge.security import passwords, tokens
from solutionforge.security.rbac import Permission, Role
from solutionforge.services import audit_service, auth_service
from solutionforge.services.audit_service import RequestMeta
from solutionforge.services.auth_service import TokenPair

if TYPE_CHECKING:
    from fastapi import FastAPI

log = get_logger(__name__)

DEMO_ORG_SLUG = "solutionforge-demo"
DEMO_ORG_NAME = "Acme Retail (public demo)"
# ``.invalid`` is reserved (RFC 2606): registration rejects it, so nobody can claim these.
DEMO_OWNER_EMAIL = "owner@demo.solutionforge.invalid"
DEMO_GUEST_EMAIL = "guest@demo.solutionforge.invalid"
DEMO_WORKFLOW_NAME = "Customer support: late orders"
# Read permissions added on top of VIEWER for the guest only. Never a write permission.
DEMO_GUEST_GRANTS = frozenset({Permission.AUDIT_READ, Permission.USAGE_READ})

_SYSTEM = RequestMeta(ip_address=None, request_id="demo-seed")

# Live executions, (re)started on startup when none is still active (approvals expire):
# they stop at the human-approval steps, which fills the approvals inbox.
_LIVE_KEY = "demo-live:"
_LIVE = (
    ("O-50011", "Sixteen days late. I'd like some compensation please."),
    ("O-50021", "Still waiting, call me on +1 415 555 2671."),
    ("O-50001", "Just checking where my order is."),
)


@dataclass(frozen=True, slots=True)
class DemoIdentities:
    organization_id: uuid.UUID
    owner_id: uuid.UUID
    guest_id: uuid.UUID


def is_demo_guest(user: User) -> bool:
    return user.email == DEMO_GUEST_EMAIL


def _unusable_password_hash() -> str:
    # A hash of a random secret nobody keeps: /auth/login can never succeed for this user.
    return passwords.hash_password(secrets.token_urlsafe(32))


async def _get_or_create_user(session: AsyncSession, email: str, display_name: str) -> User:
    user = await session.scalar(sa.select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash=_unusable_password_hash(), display_name=display_name)
        session.add(user)
        await session.flush()
    else:
        user.is_active = True
    return user


async def ensure_demo_identities(session: AsyncSession) -> DemoIdentities:
    """Create (or repair) the demo organization, its owner and its VIEWER guest.

    Idempotent: safe on every startup and from concurrent processes (a lost race on the
    unique email/slug constraints is retried once against the winner's rows).
    """
    try:
        return await _ensure(session)
    except IntegrityError:
        await session.rollback()
        return await _ensure(session)


async def _ensure(session: AsyncSession) -> DemoIdentities:
    owner = await _get_or_create_user(session, DEMO_OWNER_EMAIL, "Demo owner")
    guest = await _get_or_create_user(session, DEMO_GUEST_EMAIL, "Demo guest (read-only)")
    org = await session.scalar(sa.select(Organization).where(Organization.slug == DEMO_ORG_SLUG))
    if org is None:
        org = Organization(name=DEMO_ORG_NAME, slug=DEMO_ORG_SLUG, created_by_user_id=owner.id)
        session.add(org)
        await session.flush()
        audit_service.record(
            session,
            event_type=AuditEventType.ORG_CREATED,
            request=_SYSTEM,
            actor_user_id=owner.id,
            organization_id=org.id,
            resource_type="organization",
            resource_id=org.id,
            metadata={"name": DEMO_ORG_NAME, "slug": DEMO_ORG_SLUG, "via": "demo_seed"},
        )
    for user, role in ((owner, Role.OWNER), (guest, Role.VIEWER)):
        m = await session.scalar(
            sa.select(Membership).where(
                Membership.organization_id == org.id, Membership.user_id == user.id
            )
        )
        if m is None:
            session.add(Membership(organization_id=org.id, user_id=user.id, role=role))
            audit_service.record(
                session,
                event_type=AuditEventType.MEMBER_ADDED,
                request=_SYSTEM,
                actor_user_id=owner.id,
                organization_id=org.id,
                resource_type="user",
                resource_id=user.id,
                metadata={"role": role.value, "via": "demo_seed"},
            )
        elif m.role != role:
            m.role = role  # the guest is VIEWER, always: repaired on every startup
    # The guest belongs to the demo organization only.
    await session.execute(
        sa.delete(Membership).where(
            Membership.user_id == guest.id, Membership.organization_id != org.id
        )
    )
    ids = DemoIdentities(organization_id=org.id, owner_id=owner.id, guest_id=guest.id)
    await session.commit()
    return ids


async def guest_session(
    session: AsyncSession, settings: Settings, *, request: RequestMeta
) -> tuple[TokenPair, uuid.UUID]:
    """Issue a token pair for the read-only demo guest (callers check the feature flag)."""
    ids = await ensure_demo_identities(session)
    guest = await session.get(User, ids.guest_id)
    if guest is None:  # pragma: no cover - just created above
        raise NotFound("Demo is not available")
    guest.last_login_at = utcnow()
    pair = auth_service.issue_session(session, settings, guest.id)
    audit_service.record(
        session,
        event_type=AuditEventType.LOGIN_SUCCEEDED,
        request=request,
        actor_user_id=guest.id,
        resource_type="user",
        resource_id=guest.id,
        metadata={"via": "demo"},
    )
    await session.commit()
    return pair, ids.organization_id


def _find_cases() -> Path:
    """The repo's ``cases/support`` (searched upwards), or ``SF_DEMO_CASE_DIR``."""
    if env := os.environ.get("SF_DEMO_CASE_DIR"):
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "cases" / "support"
        if candidate.is_dir():
            return candidate
    return Path("cases") / "support"


class _Client:
    """Calls the app in-process as the demo owner, so seeding uses the same validated
    routes (and writes the same audit trail) as a real user would."""

    def __init__(self, http: Any, org: uuid.UUID, token: str) -> None:
        self.http = http
        self.base = f"/api/v1/orgs/{org}"
        self.headers = {"Authorization": f"Bearer {token}"}

    async def call(self, method: str, path: str, expect: int, body: Any = None) -> Any:
        r = await self.http.request(method, self.base + path, json=body, headers=self.headers)
        if r.status_code != expect:
            raise RuntimeError(f"demo seed {method} {path}: {r.status_code} {r.text[:300]}")
        return r.json()


async def seed_demo_content(
    app: FastAPI, ids: DemoIdentities, *, case_dir: Path | None = None
) -> dict[str, Any]:
    """Populate the demo organization. Idempotent: each part is created only when missing,
    and live executions are started only when nothing is pending or in flight (approvals
    expire, so a restart tops the inbox back up)."""
    import httpx

    folder = case_dir or _find_cases()
    definition = json.loads((folder / "workflow.json").read_text(encoding="utf-8"))
    dataset = json.loads((folder / "dataset.json").read_text(encoding="utf-8"))
    token = tokens.issue_access_token(ids.owner_id, app.state.settings).token
    transport = httpx.ASGITransport(app=app)
    summary: dict[str, Any] = {"created": []}
    async with httpx.AsyncClient(transport=transport, base_url="http://demo-seed") as http:
        c = _Client(http, ids.organization_id, token)
        workflows = await c.call("GET", "/workflows", 200)
        wf = next((w["id"] for w in workflows if w["name"] == DEMO_WORKFLOW_NAME), None)
        if wf is None:
            await c.call("POST", "/demo-data", 200)
            await c.call(
                "PUT",
                "/tools/email.send_message",
                200,
                {
                    "config": {"from_address": "support@acme.example"},
                    "credentials": {"api_key": "simulated-provider-key"},
                },
            )
            wf = (
                await c.call(
                    "POST",
                    "/workflows",
                    201,
                    {
                        "name": DEMO_WORKFLOW_NAME,
                        "description": "Late-order triage: goodwill credit and customer "
                        "email both need a human approval.",
                    },
                )
            )["id"]
            await c.call("POST", f"/workflows/{wf}/versions", 201, {"definition": definition})
            await c.call("POST", f"/workflows/{wf}/deployments", 201, {"version": 1})
            summary["created"].append("workflow")

        datasets = await c.call("GET", "/evaluation/datasets", 200)
        if not any(d["workflow_id"] == wf for d in datasets):
            body = {"workflow_id": wf, "name": dataset["name"]}
            ds = (await c.call("POST", "/evaluation/datasets", 201, body))["id"]
            for case in dataset["cases"]:
                await c.call(
                    "POST",
                    f"/evaluation/datasets/{ds}/cases",
                    201,
                    {
                        "name": case["name"][:120],
                        "input": case["input"],
                        "expectations": case["expectations"],
                        "tags": case.get("tags", []),
                    },
                )
            await c.call("POST", f"/evaluation/datasets/{ds}/runs", 202, {"version": 1})
            summary["created"].append("evaluation")

        # Live executions carry a "demo-live:" idempotency key, which tells them apart from
        # the evaluation run's executions (those never leave approvals pending).
        live_active = [
            e
            for e in await c.call("GET", f"/executions?workflow_id={wf}&limit=200", 200)
            if (e["idempotency_key"] or "").startswith(_LIVE_KEY)
            and e["status"] in ("queued", "running", "waiting")
        ]
        if not live_active:
            generation = utcnow().strftime("%Y%m%dT%H%M%S")
            for order, message in _LIVE:
                await c.call(
                    "POST",
                    f"/workflows/{wf}/executions",
                    202,
                    {
                        "input": {"order": order, "message": message},
                        "idempotency_key": f"{_LIVE_KEY}{order}:{generation}",
                    },
                )
            summary["created"].append("executions")
    summary["workflow_id"] = wf
    return summary


async def bootstrap(app: FastAPI, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    """Startup hook: never raises (a broken demo must not take the API down)."""
    try:
        async with sessionmaker() as session:
            ids = await ensure_demo_identities(session)
        summary = await seed_demo_content(app, ids)
        log.info("demo_seeded", organization_id=str(ids.organization_id), **summary)
    except Exception as exc:
        log.error("demo_seed_failed", error=type(exc).__name__, detail=str(exc)[:300])
