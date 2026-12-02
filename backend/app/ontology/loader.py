from pathlib import Path

import yaml

from app.config import get_settings
from app.ontology.schema import Ontology

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "ontology" / "shoe_factory.yaml"


def load_ontology(path: str | Path | None = None) -> Ontology:
    path = path or get_settings().ontology_path or DEFAULT_PATH
    with open(path, encoding="utf-8") as f:
        return Ontology.model_validate(yaml.safe_load(f))
