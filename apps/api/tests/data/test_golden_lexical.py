"""Golden test: on the real corpus, lexical retrieval still returns the committed top ten.

Needs the benchmark database loaded from the 2021 snapshot. Run with
``uv run pytest -m data --no-cov``. If a change to the pipeline moves these
rankings, that is a new configuration and needs a new run, not an edited file.
"""

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from evals import trec
from trialsieve.benchmark.topics import load_topics
from trialsieve.core.settings import Settings
from trialsieve.pipeline import lexical

pytestmark = pytest.mark.data
TOPICS = ("1", "2", "3", "4", "5")


@pytest.fixture(scope="module")
def bench_url() -> str:
    url = Settings(_env_file=None).bench_database_url
    if url is None:
        pytest.skip("TRIALSIEVE_BENCH_DATABASE_URL is not set")
    return url.get_secret_value()


async def test_full_text_search_returns_the_committed_top_ten(bench_url: str) -> None:
    path = trec.run_path("lexical-pg", 2021, "full")
    if not path.exists():
        pytest.skip("no committed lexical-pg run yet")
    committed = trec.read_run(path)
    config = trec.Config.load("lexical-pg")
    topics = {topic.number: topic for topic in load_topics(2021)}
    engine = create_async_engine(bench_url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            for number in TOPICS:
                hits = await lexical.search(
                    connection, topics[number].text, limit=10, config=config.pg
                )
                assert [hit.nct_id for hit in hits] == committed[number][:10], number
    finally:
        await engine.dispose()
