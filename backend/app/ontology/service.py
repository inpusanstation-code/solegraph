"""Read access to the ontology graph: objects, neighbours.

Every type, property and link name is checked against the ontology before it is
put into a Cypher query, so a request can never name something the ontology
doesn't define (and can't inject Cypher).
"""

from typing import Any

from neo4j.time import Date, DateTime

from app.db import graph
from app.errors import BadRequestError, NotFoundError
from app.ontology.schema import ObjectType, Ontology

MAX_DEPTH = 3
MAX_LIMIT = 500


def to_json(value: Any) -> Any:
    if isinstance(value, (Date, DateTime)):
        return value.iso_format()
    return value


def props(node) -> dict[str, Any]:
    return {k: to_json(v) for k, v in dict(node).items()}


def object_type_or_404(onto: Ontology, name: str) -> ObjectType:
    try:
        return onto.object_type(name)
    except KeyError:
        raise NotFoundError(f"unknown object type '{name}'") from None


def _coerce(obj: ObjectType, name: str, raw: str) -> Any:
    prop = obj.properties.get(name)
    if prop is None:
        raise BadRequestError(f"{obj.name} has no property '{name}'")
    if prop.type == "integer":
        return int(raw)
    if prop.type == "float":
        return float(raw)
    if prop.type == "boolean":
        return raw.lower() in ("1", "true", "yes")
    if prop.type == "date":
        return Date.from_iso_format(raw)
    return raw


async def list_objects(
    onto: Ontology, type_name: str, filters: dict[str, str], limit: int, offset: int
) -> dict:
    obj = object_type_or_404(onto, type_name)
    if not 1 <= limit <= MAX_LIMIT:
        raise BadRequestError(f"limit must be between 1 and {MAX_LIMIT}")
    try:
        params = {f"p_{k}": _coerce(obj, k, v) for k, v in filters.items()}
    except ValueError as exc:
        raise BadRequestError(f"bad filter value: {exc}") from None
    where = " AND ".join(f"n.{k} = $p_{k}" for k in filters)
    clause = f"WHERE {where}" if where else ""
    query = (
        f"MATCH (n:{obj.name}) {clause} "
        f"RETURN n ORDER BY n.{obj.primary_key} SKIP $offset LIMIT $limit"
    )
    count_query = f"MATCH (n:{obj.name}) {clause} RETURN count(n) AS total"
    async with graph.get_driver().session() as s:
        rows = [
            props(r["n"]) async for r in await s.run(query, offset=offset, limit=limit, **params)
        ]
        total = (await (await s.run(count_query, **params)).single())["total"]
    return {"type": obj.name, "total": total, "offset": offset, "items": rows}


async def get_object(onto: Ontology, type_name: str, key: str) -> dict:
    obj = object_type_or_404(onto, type_name)
    query = (
        f"MATCH (n:{obj.name} {{{obj.primary_key}: $key}}) "
        "OPTIONAL MATCH (n)-[r]-() "
        "RETURN n, type(r) AS link, "
        "CASE WHEN startNode(r) = n THEN 'out' ELSE 'in' END AS dir, count(r) AS c"
    )
    async with graph.get_driver().session() as s:
        records = [r async for r in await s.run(query, key=key)]
    if not records:
        raise NotFoundError(f"{obj.name} '{key}' not found")
    links = [
        {"link": r["link"], "direction": r["dir"], "count": r["c"]} for r in records if r["link"]
    ]
    return {
        "type": obj.name,
        "key": key,
        "title": to_json(records[0]["n"].get(obj.title_property)),
        "properties": props(records[0]["n"]),
        "links": sorted(links, key=lambda x: (x["link"], x["direction"])),
    }


async def neighbors(
    onto: Ontology,
    type_name: str,
    key: str,
    link: str | None,
    depth: int,
    limit: int,
) -> dict:
    """Subgraph around one object, shaped for a graph view: nodes + edges."""
    obj = object_type_or_404(onto, type_name)
    if not 1 <= depth <= MAX_DEPTH:
        raise BadRequestError(f"depth must be between 1 and {MAX_DEPTH}")
    if link is not None and link not in {lk.name for lk in onto.link_types}:
        raise BadRequestError(f"unknown link type '{link}'")
    rel = f":{link}" if link else ""
    query = (
        f"MATCH (start:{obj.name} {{{obj.primary_key}: $key}}) "
        f"OPTIONAL MATCH path = (start)-[{rel}*1..{depth}]-(other) "
        "WITH start, path LIMIT $limit "
        "RETURN start, path"
    )
    pk_of = {o.name: o.primary_key for o in onto.object_types}
    title_of = {o.name: o.title_property for o in onto.object_types}

    def node_view(n) -> dict:
        label = next(iter(n.labels))
        return {
            "id": f"{label}:{n[pk_of[label]]}",
            "type": label,
            "key": n[pk_of[label]],
            "title": to_json(n.get(title_of[label])),
        }

    nodes: dict[str, dict] = {}
    edges: dict[str, dict] = {}
    async with graph.get_driver().session() as s:
        result = await s.run(query, key=key, limit=limit)
        found = False
        async for r in result:
            found = True
            start = node_view(r["start"])
            nodes[start["id"]] = start
            if r["path"] is None:
                continue
            for n in r["path"].nodes:
                v = node_view(n)
                nodes[v["id"]] = v
            for e in r["path"].relationships:
                src, dst = node_view(e.start_node), node_view(e.end_node)
                eid = f"{src['id']}-{e.type}->{dst['id']}"
                edges[eid] = {"id": eid, "source": src["id"], "target": dst["id"], "type": e.type}
    if not found:
        raise NotFoundError(f"{obj.name} '{key}' not found")
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}
