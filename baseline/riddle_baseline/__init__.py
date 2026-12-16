"""The baseline agent of RIDDLE: a single LLM agent that answers a question over a data space of SPARQL
endpoints by calling tools, and asks the user when the wording leaves a choice open.

Public API::

    from riddle_baseline import SingleAgent, SchemaStore, build_ranker, build_agent_llm
    from riddle_baseline.users import AutoProxy

    agent = SingleAgent(build_agent_llm("deepseek-chat"), build_ranker("baseline"))
    result = await agent.run("How deep is the deepest well?", user=AutoProxy())

The simulated user of the benchmark is :class:`riddle_baseline.benchmark.axis_user.AxisUserProxy`; batch runs
on the blocks and their scores are in :mod:`riddle_baseline.benchmark.cells_run`.
"""

from riddle_baseline.agent import SYSTEM_PROMPT, SingleAgent
from riddle_baseline.benchmark.llm import build_agent_llm, build_chat_model
from riddle_baseline.catalog import Catalog, CatalogEntry, get_catalog
from riddle_baseline.rankers import build_ranker
from riddle_baseline.schema import SchemaStore
from riddle_baseline.users import AutoProxy, HumanProxy, UserProxy

__version__ = "1.0.0"

__all__ = ["AutoProxy", "Catalog", "CatalogEntry", "HumanProxy", "SYSTEM_PROMPT", "SchemaStore", "SingleAgent",
           "UserProxy", "__version__", "build_agent_llm", "build_chat_model", "build_ranker", "get_catalog"]
