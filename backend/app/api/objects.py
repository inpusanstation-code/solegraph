from functools import lru_cache

from fastapi import APIRouter, Query, Request

from app.ontology import Ontology, load_ontology, service

router = APIRouter(tags=["ontology"])

RESERVED = {"limit", "offset"}


@lru_cache
def get_ontology() -> Ontology:
    return load_ontology()


@router.get("/ontology")
async def ontology_summary() -> dict:
    """Object, link and action types, read straight from the ontology YAML."""
    onto = get_ontology()
    return {
        "ontology": onto.ontology,
        "version": onto.version,
        "object_types": [
            {
                "name": o.name,
                "display_name": o.display_name,
                "description": o.description,
                "primary_key": o.primary_key,
                "properties": {k: v.model_dump(exclude_none=True) for k, v in o.properties.items()},
            }
            for o in onto.object_types
        ],
        "link_types": [
            {
                "name": lk.name,
                "from": lk.from_,
                "to": lk.to,
                "cardinality": lk.cardinality,
                "description": lk.description,
            }
            for lk in onto.link_types
        ],
        "action_types": [
            {
                "name": a.name,
                "display_name": a.display_name,
                "target": a.target,
                "parameters": {k: v.model_dump() for k, v in a.parameters.items()},
            }
            for a in onto.action_types
        ],
    }


@router.get("/objects/{type_name}")
async def list_objects(
    type_name: str,
    request: Request,
    limit: int = Query(50, description="1-500"),
    offset: int = Query(0, ge=0),
) -> dict:
    """List objects of a type. Any other query parameter filters by property,
    e.g. `/objects/MaterialLot?status=quarantined`."""
    filters = {k: v for k, v in request.query_params.items() if k not in RESERVED}
    return await service.list_objects(get_ontology(), type_name, filters, limit, offset)


@router.get("/objects/{type_name}/{key}")
async def get_object(type_name: str, key: str) -> dict:
    return await service.get_object(get_ontology(), type_name, key)


@router.get("/objects/{type_name}/{key}/neighbors")
async def neighbors(
    type_name: str,
    key: str,
    link: str | None = None,
    depth: int = Query(1, description="1-3"),
    limit: int = Query(200, ge=1, le=1000),
) -> dict:
    return await service.neighbors(get_ontology(), type_name, key, link, depth, limit)
