# Ontology definitions

`shoe_factory.yaml` declares the Object / Link / Action types of the demo domain. It is validated at load time by `backend/app/ontology/schema.py`. The sync pipeline, API and agent tools all read this file, so swapping it swaps the domain.

Design rationale: [docs/ontology-design.md](../docs/ontology-design.md)
