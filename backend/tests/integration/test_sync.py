import asyncio

from app.db import graph
from app.ontology import load_ontology
from app.pipeline.sync import graph_counts


def test_graph_matches_source_rows(seeded_graph):
    async def run():
        actual = await graph_counts(load_ontology())
        await graph.close()
        return actual

    assert asyncio.run(run()) == seeded_graph
