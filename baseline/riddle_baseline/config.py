"""Settings and file locations of the baseline.

Everything configurable comes from environment variables (or a ``.env`` file
found by walking up from the working directory or the package root). A missing
location raises with the name of the variable that sets it.

File locations follow the layout of the RIDDLE repository: the catalogue in
``<RIDDLE_ROOT>/catalog/``, the blocks and the task statement in
``<RIDDLE_ROOT>/blocks/``. ``RIDDLE_ROOT`` defaults to the directory above
``baseline/``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parent  # baseline/
RIDDLE_ROOT_DEFAULT = REPO_ROOT.parent  # the RIDDLE repository


def _find_env_file() -> str | None:
    """First ``.env`` found upward from the CWD, then upward from ``baseline/``."""
    for base in (Path.cwd(), REPO_ROOT):
        for directory in (base, *base.parents):
            candidate = directory / ".env"
            if candidate.is_file():
                return str(candidate)
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # LLM providers
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    # takes over once OpenAI says the budget of OPENAI_API_KEY is used up (key_fallback); empty: no fallback
    openai_api_key_fallback: str = Field(default="", alias="OPENAI_API_KEY_FALLBACK")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    # The one OpenRouter provider (endpoint tag, e.g. "cerebras/fp16") every request goes to, without fallback:
    # OpenRouter otherwise spreads requests over providers that serve the same model at other precisions, and a
    # benchmark run must name what it ran on. Empty: OpenRouter's own routing.
    openrouter_provider: str = Field(default="", alias="OPENROUTER_PROVIDER")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL"
    )
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")

    # Models
    agent_model: str = Field(default="deepseek-chat", alias="RIDDLE_AGENT_MODEL")
    # The model that makes the decisions of the simulated user (Sect. 6.1 of the paper: DeepSeek)
    simulated_user: str = Field(default="deepseek-chat", alias="RIDDLE_SIMULATED_USER")
    # The embedding model of the search tools (the baseline runs of the paper use text-embedding-3-large).
    openai_embedding_model: str = Field(
        default="text-embedding-3-large", alias="OPENAI_EMBEDDING_MODEL"
    )
    # Softmax temperature over cosine similarities. It shapes only the probabilities, which the baseline does not
    # show; the order of the candidates does not depend on it.
    local_ranker_temperature: float = Field(
        default=0.01, alias="RIDDLE_LOCAL_RANKER_TEMPERATURE"
    )

    # Locations
    riddle_root: Path = Field(default=RIDDLE_ROOT_DEFAULT, alias="RIDDLE_ROOT")
    # class semantic models (datasets/<FAMILY>/class_semantic_models/), the embedding cache (cache/)
    data_dir: Path = Field(default=REPO_ROOT / "data", alias="RIDDLE_DATA_DIR")
    # Benchmark name of an endpoint -> the identifier the catalogue shows (JSON {"ids": {...}}); default
    # <RIDDLE_ROOT>/catalog/endpoint_public_ids.json. Without it the names are the identifiers.
    public_ids_raw: str = Field(default="", alias="RIDDLE_PUBLIC_IDS")
    # Optional port map of the endpoints (JSON with "participants", "partitions", "federation"); without it the
    # endpoints and their URLs are taken from the catalogue.
    port_map_raw: str = Field(default="", alias="RIDDLE_PORT_MAP")

    # Runs: the budget of one run is a number of LLM tokens (0 = no token cap). A run has no time
    # cap unless one is set here: how long the endpoints take to answer is not the model's doing.
    run_token_cap: int = Field(default=1_000_000, alias="RIDDLE_RUN_TOKEN_CAP")
    run_timeout_seconds: float | None = Field(default=None, alias="RIDDLE_RUN_TIMEOUT_SECONDS")
    # How many questions the simulated user of a block cell answers in one run (0 = no limit); every further
    # question gets a fixed reply and is not judged. The task statement tells the agent this number in words
    # ("at most six questions"): change both together.
    user_question_limit: int = Field(default=6, alias="RIDDLE_USER_QUESTION_LIMIT")

    # The server the data space runs on. Before a run starts, a batch asks it how much memory it still has and
    # waits while that is too little: a server that runs out of memory ends processes of the data space in the
    # middle of a run. The command prints the server's /proc/meminfo (e.g. "ssh my-server cat /proc/meminfo");
    # empty or "off": the server is not watched. Counted is available memory plus free swap.
    server_memory_command: str = Field(default="", alias="RIDDLE_SERVER_MEMORY_COMMAND")
    server_min_memory_gb: float = Field(default=30.0, alias="RIDDLE_SERVER_MIN_MEMORY_GB")
    # Before a run starts, no query of an earlier run may still be running in the databases of the data space
    # (an abandoned query can run on for long after the agent gave up on it, and hold an endpoint's few
    # connections): the batch waits until this command prints 0, the number of database queries running for
    # more than a few seconds. Empty or "off": the databases are not watched.
    server_busy_command: str = Field(default="", alias="RIDDLE_SERVER_BUSY_COMMAND")

    # Building the class semantic models (scripts/build_csm.py --from-database): read access to the databases the
    # mappings read. Not used by the agent, which sees the endpoints only.
    build_db_host: str = Field(default="", alias="RIDDLE_BUILD_DB_HOST")
    build_db_port: int = Field(default=5432, alias="RIDDLE_BUILD_DB_PORT")
    build_db_user: str = Field(default="", alias="RIDDLE_BUILD_DB_USER")
    build_db_password: str = Field(default="", alias="RIDDLE_BUILD_DB_PASSWORD")

    @property
    def benchmark_dir(self) -> Path:
        path = Path(self.riddle_root)
        if not path.is_dir():
            raise RuntimeError(f"RIDDLE_ROOT={str(path)!r} is not a directory. Point it at the RIDDLE repository "
                               "(it holds catalog/ and blocks/).")
        return path

    @property
    def catalog_file(self) -> Path:
        return self.benchmark_dir / "catalog" / "endpoints_catalog.ttl"

    @property
    def blocks_file(self) -> Path:
        return self.benchmark_dir / "blocks" / "blocks.yaml"

    @property
    def task_statement_file(self) -> Path:
        return self.benchmark_dir / "blocks" / "task_statement.md"

    @property
    def public_ids_file(self) -> Path:
        if self.public_ids_raw:
            return Path(self.public_ids_raw)
        return self.benchmark_dir / "catalog" / "endpoint_public_ids.json"

    @property
    def port_map_file(self) -> Path | None:
        return Path(self.port_map_raw) if self.port_map_raw else None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """For tests that change environment variables."""
    get_settings.cache_clear()


def datasets_dir() -> Path:
    return get_settings().data_dir / "datasets"


def semantic_models_path(dataset: str) -> Path:
    return datasets_dir() / dataset / "class_semantic_models"


@lru_cache(maxsize=1)
def available_datasets() -> tuple[str, ...]:
    """Every dataset under ``RIDDLE_DATA_DIR/datasets`` that carries class semantic models.

    Raises when there are none: an empty data space would make every run look
    like "the agent found nothing" instead of "nothing was configured".
    """
    base = datasets_dir()
    if not base.is_dir():
        raise RuntimeError(
            f"No datasets directory at {base}. Set RIDDLE_DATA_DIR or generate the "
            f"class semantic models with scripts/build_csm.py."
        )
    found = tuple(
        sorted(
            p.name
            for p in base.iterdir()
            if p.is_dir()
            and (p / "class_semantic_models").is_dir()
            and any((p / "class_semantic_models").glob("*.ttl"))
        )
    )
    if not found:
        raise RuntimeError(f"No class semantic models under {base}")
    return found


def benchmark_dir() -> Path:
    return get_settings().benchmark_dir


def cache_dir() -> Path:
    path = get_settings().data_dir / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path

