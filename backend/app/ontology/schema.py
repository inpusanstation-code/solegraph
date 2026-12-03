"""Typed model of an ontology YAML file, with cross-reference validation.

A broken ontology (a link to an unknown type, an action that sets a property the
target doesn't have, an enum value that isn't allowed) fails at load time with a
message that names the exact place, instead of failing later inside a query.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

PropertyKind = Literal["string", "integer", "float", "boolean", "date", "datetime"]


class Property(BaseModel):
    type: PropertyKind
    enum: list[str] | None = None
    nullable: bool = False


class ObjectType(BaseModel):
    name: str
    display_name: str
    description: str = ""
    source: str
    primary_key: str
    title_property: str
    properties: dict[str, Property]

    @model_validator(mode="after")
    def _keys_exist(self) -> "ObjectType":
        for field in ("primary_key", "title_property"):
            value = getattr(self, field)
            if value not in self.properties:
                raise ValueError(f"{self.name}: {field} '{value}' is not a property")
        return self


class LinkSource(BaseModel):
    table: str
    from_key: str
    to_key: str


class LinkType(BaseModel):
    name: str
    description: str = ""
    from_: str = Field(alias="from")
    to: str
    cardinality: Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]
    source: LinkSource
    properties: dict[str, Property] = {}


class Parameter(BaseModel):
    type: PropertyKind
    required: bool = False


class Precondition(BaseModel):
    property: str
    equals: Any = None
    in_: list[Any] | None = Field(default=None, alias="in")

    @model_validator(mode="after")
    def _one_check(self) -> "Precondition":
        if (self.equals is None) == (self.in_ is None):
            raise ValueError(f"precondition on '{self.property}' needs exactly one of equals/in")
        return self


class Effect(BaseModel):
    property: str
    set: Any = None
    from_parameter: str | None = None

    @model_validator(mode="after")
    def _one_source(self) -> "Effect":
        if (self.set is None) == (self.from_parameter is None):
            raise ValueError(f"effect on '{self.property}' needs exactly one of set/from_parameter")
        return self


class ActionType(BaseModel):
    name: str
    display_name: str
    description: str = ""
    target: str
    parameters: dict[str, Parameter]
    preconditions: list[Precondition] = []
    effects: list[Effect]


class Ontology(BaseModel):
    ontology: str
    version: int
    description: str = ""
    object_types: list[ObjectType]
    link_types: list[LinkType]
    action_types: list[ActionType] = []

    def object_type(self, name: str) -> ObjectType:
        for o in self.object_types:
            if o.name == name:
                return o
        raise KeyError(name)

    @model_validator(mode="after")
    def _cross_references(self) -> "Ontology":
        errors: list[str] = []
        for kind, items in (
            ("object type", self.object_types),
            ("link type", self.link_types),
            ("action type", self.action_types),
        ):
            names = [i.name for i in items]
            dupes = {n for n in names if names.count(n) > 1}
            if dupes:
                errors.append(f"duplicate {kind} names: {sorted(dupes)}")

        # Names end up in SQL and Cypher, so only plain identifiers are allowed
        idents: list[str] = []
        for o in self.object_types:
            idents += [o.name, o.source, *o.properties]
        for lk in self.link_types:
            idents += [
                lk.name,
                lk.source.table,
                lk.source.from_key,
                lk.source.to_key,
                *lk.properties,
            ]
        bad_idents = sorted({i for i in idents if not IDENT.fullmatch(i)})
        if bad_idents:
            errors.append(f"not plain identifiers: {bad_idents}")

        objects = {o.name: o for o in self.object_types}
        for link in self.link_types:
            for end in (link.from_, link.to):
                if end not in objects:
                    errors.append(f"link {link.name}: unknown object type '{end}'")

        for action in self.action_types:
            target = objects.get(action.target)
            if target is None:
                errors.append(f"action {action.name}: unknown target '{action.target}'")
                continue
            pk_param = action.parameters.get(target.primary_key)
            if pk_param is None or not pk_param.required:
                errors.append(
                    f"action {action.name}: needs required parameter '{target.primary_key}'"
                )
            checks = [
                (p.property, [p.equals] if p.in_ is None else p.in_) for p in action.preconditions
            ]
            checks += [(e.property, [e.set] if e.set is not None else []) for e in action.effects]
            for prop_name, values in checks:
                prop = target.properties.get(prop_name)
                if prop is None:
                    errors.append(
                        f"action {action.name}: '{prop_name}' is not a property of {target.name}"
                    )
                    continue
                bad = [v for v in values if prop.enum and v not in prop.enum]
                if bad:
                    errors.append(
                        f"action {action.name}: {bad} not allowed for {target.name}.{prop_name}"
                    )
            for effect in action.effects:
                if effect.from_parameter and effect.from_parameter not in action.parameters:
                    errors.append(
                        f"action {action.name}: effect uses unknown parameter '{effect.from_parameter}'"
                    )

        if errors:
            raise ValueError("invalid ontology:\n  - " + "\n  - ".join(errors))
        return self
