"""Actions: the only way to change data through the ontology (the "kinetic" layer).

Lifecycle, like a purchase request at a company:

    propose  ->  proposed  --approve-->  applied   (source DB + graph updated)
                           --approve-->  failed    (preconditions no longer hold)
                           --reject--->  rejected

Every step is written to `action_log`, so there is always an audit trail of who
asked for what, who decided, and what happened. Nothing changes until a person
approves - that includes proposals made by the AI agent.
"""

import json
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db import graph, postgres
from app.errors import BadRequestError, ConflictError, NotFoundError
from app.ontology.schema import ActionType, ObjectType, Ontology

STATUSES = ("proposed", "approved", "rejected", "applied", "failed")


def action_type_or_404(onto: Ontology, name: str) -> ActionType:
    for action in onto.action_types:
        if action.name == name:
            return action
    raise NotFoundError(f"unknown action type '{name}'")


def validate_parameters(action: ActionType, raw: dict[str, Any]) -> dict[str, Any]:
    """Check the request against the action's parameter list and convert types.
    Returns JSON-friendly values (dates stay ISO strings) for the log."""
    unknown = set(raw) - set(action.parameters)
    if unknown:
        raise BadRequestError(f"{action.name} has no parameter(s): {', '.join(sorted(unknown))}")
    clean: dict[str, Any] = {}
    for name, spec in action.parameters.items():
        value = raw.get(name)
        if value in (None, ""):
            if spec.required:
                raise BadRequestError(f"parameter '{name}' is required")
            continue
        try:
            if spec.type == "date":
                value = date.fromisoformat(str(value)).isoformat()
            elif spec.type == "integer":
                value = int(value)
            elif spec.type == "float":
                value = float(value)
            elif spec.type == "string":
                value = str(value).strip()
        except ValueError:
            raise BadRequestError(f"parameter '{name}' must be a {spec.type}") from None
        clean[name] = value
    return clean


def check_preconditions(action: ActionType, current: dict[str, Any]) -> list[str]:
    """Return the reasons the action can't run on this object (empty list = OK)."""
    problems = []
    for pre in action.preconditions:
        value = current.get(pre.property)
        if pre.equals is not None and value != pre.equals:
            problems.append(f"{pre.property} is '{value}', needs '{pre.equals}'")
        if pre.in_ is not None and value not in pre.in_:
            problems.append(f"{pre.property} is '{value}', needs one of {pre.in_}")
    return problems


def planned_changes(action: ActionType, params: dict[str, Any]) -> dict[str, Any]:
    return {
        e.property: (e.set if e.from_parameter is None else params[e.from_parameter])
        for e in action.effects
    }


def _target(onto: Ontology, action: ActionType) -> ObjectType:
    return onto.object_type(action.target)


def _db_value(obj: ObjectType, prop: str, value: Any) -> Any:
    if obj.properties[prop].type == "date" and isinstance(value, str):
        return date.fromisoformat(value)
    return value


async def _load_current(
    conn: AsyncConnection, obj: ObjectType, key: str, lock: bool = False
) -> dict[str, Any]:
    sql = f"SELECT * FROM {obj.source} WHERE {obj.primary_key} = :key"
    row = (await conn.execute(text(sql + (" FOR UPDATE" if lock else "")), {"key": key})).first()
    if row is None:
        raise NotFoundError(f"{obj.name} '{key}' not found")
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in row._mapping.items()}


def _log_row(row) -> dict[str, Any]:
    out = dict(row._mapping)
    for k in ("created_at", "decided_at"):
        if out.get(k) is not None:
            out[k] = out[k].isoformat()
    return out


async def propose(
    onto: Ontology, type_name: str, parameters: dict, proposed_by: str, note: str | None
) -> dict:
    action = action_type_or_404(onto, type_name)
    params = validate_parameters(action, parameters)
    obj = _target(onto, action)
    async with postgres.get_engine().begin() as conn:
        current = await _load_current(conn, obj, params[obj.primary_key])
        problems = check_preconditions(action, current)
        if problems:
            raise ConflictError(f"{action.name} not possible: " + "; ".join(problems))
        row = (
            await conn.execute(
                text(
                    "INSERT INTO action_log (action_type, parameters, status, proposed_by, note) "
                    "VALUES (:t, CAST(:p AS jsonb), 'proposed', :by, :note) RETURNING *"
                ),
                {"t": action.name, "p": json.dumps(params), "by": proposed_by, "note": note},
            )
        ).first()
    return _log_row(row) | {"changes": planned_changes(action, params), "current": current}


async def get(action_id: int) -> dict:
    async with postgres.get_engine().connect() as conn:
        row = (
            await conn.execute(
                text("SELECT * FROM action_log WHERE action_id = :id"), {"id": action_id}
            )
        ).first()
    if row is None:
        raise NotFoundError(f"action {action_id} not found")
    return _log_row(row)


async def list_actions(status: str | None, limit: int) -> list[dict]:
    if status is not None and status not in STATUSES:
        raise BadRequestError(f"status must be one of {', '.join(STATUSES)}")
    sql = "SELECT * FROM action_log"
    if status:
        sql += " WHERE status = :status"
    sql += " ORDER BY action_id DESC LIMIT :limit"
    async with postgres.get_engine().connect() as conn:
        rows = (await conn.execute(text(sql), {"status": status, "limit": limit})).all()
    return [_log_row(r) for r in rows]


async def _decide(conn: AsyncConnection, action_id: int, status: str, by: str, note: str | None):
    row = (
        await conn.execute(
            text(
                "UPDATE action_log SET status = :s, decided_by = :by, decided_at = now(), "
                "note = COALESCE(:note, note) WHERE action_id = :id RETURNING *"
            ),
            {"s": status, "by": by, "note": note, "id": action_id},
        )
    ).first()
    return _log_row(row)


async def _lock_proposed(conn: AsyncConnection, action_id: int):
    row = (
        await conn.execute(
            text("SELECT * FROM action_log WHERE action_id = :id FOR UPDATE"), {"id": action_id}
        )
    ).first()
    if row is None:
        raise NotFoundError(f"action {action_id} not found")
    if row.status != "proposed":
        raise ConflictError(f"action {action_id} is already {row.status}")
    return row


async def reject(action_id: int, decided_by: str, note: str | None) -> dict:
    async with postgres.get_engine().begin() as conn:
        await _lock_proposed(conn, action_id)
        return await _decide(conn, action_id, "rejected", decided_by, note)


async def approve(onto: Ontology, action_id: int, decided_by: str) -> dict:
    """Re-check the preconditions (the world may have changed since the proposal),
    then write the change to the source database and mirror it into the graph."""
    async with postgres.get_engine().begin() as conn:
        log = await _lock_proposed(conn, action_id)
        if log.proposed_by == decided_by:
            # separation of duties: nobody approves their own proposal
            raise ConflictError("you cannot approve your own proposal")
        action = action_type_or_404(onto, log.action_type)
        obj = _target(onto, action)
        params = log.parameters
        key = params[obj.primary_key]
        current = await _load_current(conn, obj, key, lock=True)
        problems = check_preconditions(action, current)
        if problems:
            return await _decide(conn, action_id, "failed", decided_by, "; ".join(problems))
        changes = planned_changes(action, params)
        assignments = ", ".join(f"{p} = :v_{p}" for p in changes)
        await conn.execute(
            text(f"UPDATE {obj.source} SET {assignments} WHERE {obj.primary_key} = :key"),
            {"key": key} | {f"v_{p}": _db_value(obj, p, v) for p, v in changes.items()},
        )
        result = await _decide(conn, action_id, "applied", decided_by, None)
    # Source DB committed: mirror the same change into the graph (writeback).
    sets = ", ".join(f"n.{p} = $v_{p}" for p in changes)
    async with graph.get_driver().session() as s:
        await s.run(
            f"MATCH (n:{obj.name} {{{obj.primary_key}: $key}}) SET {sets}",
            key=key,
            **{f"v_{p}": _db_value(obj, p, v) for p, v in changes.items()},
        )
    return result | {"changes": changes}
