"""The M7 campaign (`runs/m7_universe.yaml`) replayed offline from the recorded yfinance fixtures.

Shared by `test_m7_e2e.py` and the M8 web tests (`web/conftest.py` builds a finished finance
campaign store from it). The universe is the recorded UK listings of four companies with recorded
profiles plus the Amsterdam and Xetra listings of ASML and SAP (quotes rebuilt from their recorded
profiles), so the screen, the profiles, prices, fundamentals and fx all replay without a network.
The lenses and the reviewer answer through one scripted `FunctionModel`.
"""

import asyncio
import functools
import json
import re
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pydantic_ai.models
import pytest
import yaml
from alpha_nodes.campaigns import build_campaign_registry
from alpha_nodes.providers.yfinance.screen import YFScreenPayload
from alpha_nodes.registry import build_registry
from click.testing import CliRunner
from lensgraph import acampaign
from lensgraph.campaign import CampaignConfig, CampaignResult, loop
from lensgraph.llm import LLMProfile, ProfileRegistry
from lensgraph.observe import Observer
from lensgraph.plan import RunResult
from lensgraph.sources import FakeClock
from lensgraph.store.location import StoreLocation
from pg_fixtures import location_for, set_store_env
from pydantic import BaseModel, ConfigDict
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from .conftest import YF_FIXTURES
from .yf_replay import YFReplay

ROOT = Path(__file__).parents[3]
RUN_YAML = ROOT / "runs" / "m7_universe.yaml"
LENSES = ["price_behaviour", "quality_value", "price_vs_fundamentals"]  # every lens in the shipped config
UK = ["BOOT.L", "BP.L", "HSBA.L", "VOD.L"]
UNIVERSE = {"GB": UK, "NL": ["ASML.AS"], "DE": ["SAP.DE"]}
PRICED_MODEL = (
    "anthropic:claude-haiku-5-5"  # a priced name, so the campaign cost cap can be checked
)
MEMBERS = 5  # Henry Boot (market cap about USD 200m) falls below the config's min_mcap_usd of 3e8
VENUES = {"GB": "XLON", "NL": "XAMS", "DE": "XETR"}  # the ig_uk_share_dealing venue of each; AT:XWBO has no fixture
PEER_MIN = 2  # `peer_distribution.min_peers` for the 5-member replayed universe
SECTORS = 4  # Energy, Financials, Communication Services, Information Technology
PREFERRED_CITES = ("profitability.roe_mean", "momentum.total_return")
CAMPAIGN_ID = "m7"
CLOCK_NOW = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)  # a Wednesday in LSE hours, the day after the fixtures' last bar


def _revenue_cells(user: str) -> list[str]:
    """The cells of the `revenue` row of the metric-major fundamentals table in a prompt."""
    row = next((ln for ln in user.splitlines() if ln.startswith("| revenue |")), "")
    return [c.strip() for c in row.strip("|").split("|")]


class ScriptedModel(FunctionModel):
    """Answers lens calls with a valid verdict and review calls with a clean review.

    Args:
        conflicts: candidates the reviewer flags `brief_conflict`.
        quality: text in a candidate's quality_value prompt (its revenue cell) -> its stance; None = abstain.

    Attributes:
        lens_calls, review_calls: requests served so far, by kind.
    """

    def __init__(
        self,
        conflicts: frozenset[str] = frozenset(),
        quality: dict[str, int | None] | None = None,
    ) -> None:
        self.conflicts = conflicts
        self.quality = quality or {}
        self.lens_calls = 0
        self.review_calls = 0
        super().__init__(self._answer, model_name=PRICED_MODEL)

    def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        user = "\n".join(
            str(p.content)
            for m in messages
            if isinstance(m, ModelRequest)
            for p in m.parts
            if isinstance(p, UserPromptPart)
        )
        ids = re.findall(r"^### \[(.+)\]$", user, flags=re.MULTILINE)
        schema = info.output_tools[0].parameters_json_schema if info.output_tools else {}
        if "summary" in schema.get("properties", {}):
            self.review_calls += 1
            payload = self._review(user, ids)
        else:
            self.lens_calls += 1
            cite = next((c for c in PREFERRED_CITES if c in ids), next(i for i in ids if "." in i))
            quality = "profitability.roe_mean" in ids
            marker = next((m for m in self.quality if m in _revenue_cells(user)), None)
            stance = self.quality[marker] if quality and marker else 1
            payload = {
                "status": "ok", "stance": stance, "conviction": "medium", "flags": [],
                "claims": [{"text": "Evidence supports the view", "direction": 1, "cites": [cite]}],
            }  # fmt: skip
        if "stance" in payload and payload["stance"] is None:
            payload = {"status": "abstained", "abstain_reason": "not applicable to industry 'Banks'", "claims": [], "flags": []}  # fmt: skip
        if info.output_tools:
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, payload)])
        return ModelResponse(parts=[TextPart(json.dumps(payload))])

    def _review(self, user: str, ids: list[str]) -> dict[str, Any]:
        """A deterministic review: two-sentence summary, one cited fit and one cited gap point.

        It carries `brief_conflict` when the dossier is a conflicting one. Cites are ids shown to the
        reviewer (a verdict for the fit, another input for the gap), as the node requires.
        """
        flags = []
        if any(f'"candidate": "{symbol}"' in user for symbol in self.conflicts):
            cite = next(i for i in ids if i.startswith("verdict."))
            flags = [{"severity": "warn", "code": "brief_conflict", "text": "Conflicts with the brief", "cites": [cite]}]  # fmt: skip
        verdict = next((i for i in ids if i.startswith("verdict.")), ids[0])
        other = next((i for i in ids if i != verdict), verdict)
        return {
            "summary": "The panel's stances agree with the brief on price behaviour and quality. "
            "Coverage of the fundamentals is thin, so the view rests on a short history.",
            "fit": [{"text": "The lens verdicts point the same way as the brief's priorities.", "cites": [verdict]}],
            "gaps": [{"text": "More annual periods would show whether the margins are durable.", "cites": [other]}],
            "flags": flags,
        }


def install_universe(replay: YFReplay) -> None:
    """Make the screen return the listings per country (`UNIVERSE`), instead of the full recorded screens."""
    recorded = YFScreenPayload.model_validate_json(
        (YF_FIXTURES / "screen" / "screen_GB.json").read_text()
    )
    quotes = {"GB": [q for q in recorded.quotes if q["symbol"] in UK]}
    for country, (symbol,) in (("NL", UNIVERSE["NL"]), ("DE", UNIVERSE["DE"])):
        info = json.loads((YF_FIXTURES / f"profile_{symbol}.json").read_text())["info"]
        quotes[country] = [{
            "symbol": symbol, "longName": info["longName"], "currency": info["currency"],
            "regularMarketPrice": info["regularMarketPrice"], "marketCap": info["marketCap"],
            "averageDailyVolume3Month": info["averageDailyVolume3Month"],
        }]  # fmt: skip
    for country, items in quotes.items():  # the broker makes the screen one entity per venue: CC:MIC
        mic = VENUES[country]
        replay.screens[f"{country}:{mic}"] = YFScreenPayload(
            country=country, mic=mic, total=len(items), quotes=items
        )


def install_peer_screens(replay: YFReplay, by_country: dict[str, list[str]]) -> None:
    """Make the unbrokered country screens (`listings` entity `CC`) list only `by_country`'s symbols.

    For the pinned-list replays (m5, m6), whose candidates have recorded profiles and prices but whose
    shipped screens name whole countries: the peers are exactly these recorded symbols, quotes rebuilt
    from their recorded profiles. A country not listed here answers empty, so its ranks fall back to the pool.
    """
    for country, symbols in by_country.items():
        quotes = []
        for symbol in symbols:
            info = json.loads((YF_FIXTURES / f"profile_{symbol}.json").read_text())["info"]
            quotes.append({
                "symbol": symbol, "longName": info["longName"], "currency": info["currency"],
                "regularMarketPrice": info["regularMarketPrice"], "marketCap": info["marketCap"],
                "averageDailyVolume3Month": info["averageDailyVolume3Month"],
            })  # fmt: skip
        replay.screens[country] = YFScreenPayload(country=country, mic=None, total=len(quotes), quotes=quotes)


def peer_nodes(nodes: dict[str, Any]) -> dict[str, Any]:
    """`nodes` with `peer_distribution` sized for the recorded fixtures (`PEER_MIN` peers, 700-day lookback)."""
    screen = nodes["peer_distribution"]["screen"]
    return {**nodes, "peer_distribution": {"screen": screen, "min_peers": PEER_MIN, "lookback_days": 700}}


def use_clock(monkeypatch: pytest.MonkeyPatch, clock: FakeClock) -> None:
    """Run the campaign's own source store on `clock`."""
    monkeypatch.setattr(
        loop, "build_source_store", functools.partial(loop.build_source_store, clock=clock)
    )


class Campaign:
    """Runs the shipped campaign config on the fake clock into one store (`location`) with a shared model."""

    def __init__(self, location: StoreLocation, clock: FakeClock, model: ScriptedModel) -> None:
        self.location, self.clock, self.model = location, clock, model
        self.profiles = ProfileRegistry(
            {"dev": LLMProfile(name="dev", model=PRICED_MODEL)},
            model_overrides={"dev": model},
        )

    @property
    def root(self) -> Path:
        """The store's directory (blobs, logs)."""
        return self.location.root

    def config(self, quota: int = SECTORS, **campaign: Any) -> CampaignConfig:
        """The shipped config narrowed to the replayed countries, with `quota` accepted wanted."""
        cfg = CampaignConfig.from_yaml(RUN_YAML)
        spec = cfg.campaign.model_dump(mode="json")
        spec["population"]["params"]["countries"] = ["GB", "NL", "DE"]
        spec["quotas"]["total_min"] = quota
        spec.update(campaign)
        raw = cfg.model_dump(mode="json") | {"campaign": spec}
        screen = {**raw["nodes"]["peer_distribution"]["screen"], "countries": ["GB", "NL", "DE"]}
        raw["nodes"] = {
            **raw["nodes"],
            "prices": {"lookback_days": 700},  # the fixtures hold ~2 years
            # The recorded universe has 5 members, so a country group never reaches the default 30
            # peers: min_peers 2 ranks the three UK names within GB and sends ASML and SAP to the pool.
            "peer_distribution": {"screen": screen, "min_peers": PEER_MIN, "lookback_days": 700},
        }
        return CampaignConfig.model_validate(raw)

    async def run(
        self, config: CampaignConfig | None = None, *, observer: Observer | None = None
    ) -> CampaignResult:
        """One campaign run (optionally observed); the id is fixed, so a second run resumes from the memo cache."""
        return await acampaign(
            config or self.config(), build_registry(), build_campaign_registry(),
            store=self.location, services={"profiles": self.profiles}, campaign_id=CAMPAIGN_ID,
            observer=observer,
        )  # fmt: skip


@contextmanager
def offline_replay(clock: FakeClock | None = None) -> Any:
    """Patch in the yfinance replay, the universe, the fake clock and the no-model-request guard.

    For callers that cannot use the function-scoped fixtures (a session-scoped store fixture).
    Yields the `YFReplay` and the `FakeClock`; everything is undone on exit.
    """
    import yfinance as yf

    clock = clock or FakeClock(CLOCK_NOW)
    with pytest.MonkeyPatch.context() as mp:
        replay = YFReplay()
        replay.install(mp)
        saved = (yf.config.debug.hide_exceptions, yf.config.network.retries)  # the provider sets these
        install_universe(replay)
        use_clock(mp, clock)
        mp.setattr(pydantic_ai.models, "ALLOW_MODEL_REQUESTS", False)
        try:
            yield replay, clock
        finally:
            yf.config.debug.hide_exceptions, yf.config.network.retries = saved


class ReplayedCampaign(BaseModel):
    """A finished replay of the default scripted campaign, shared by a module's read-only tests.

    Attributes:
        env: the `Campaign` whose store (`env.root`) holds the run; `env.model` has its final call counts.
        result: the campaign result.
        fetched: whether the run fetched anything from the (replayed) providers.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    env: Campaign
    result: CampaignResult
    fetched: bool


class StoreRun(BaseModel):
    """A finished panel run and the store it wrote, shared by a module's tests (see `offline_replay`)."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    location: StoreLocation
    result: RunResult

    @property
    def root(self) -> Path:
        """The store's directory."""
        return self.location.root


def run_default_campaign(location: StoreLocation) -> ReplayedCampaign:
    """Replay the default scripted campaign once into `location` (for a module-scoped fixture)."""
    with offline_replay() as (replay, clock):
        env = Campaign(location, clock, ScriptedModel())
        result = asyncio.run(env.run())
        return ReplayedCampaign(env=env, result=result, fetched=bool(replay.calls))


_CLI_SERVICES: dict[str, Any] = {}


def cli_services() -> dict[str, Any]:
    """Services factory the CLI campaign config names (`services:`); filled by `run_quota50_cli`."""
    return _CLI_SERVICES


class CliCampaign(BaseModel):
    """The outcome of `alpha-nodes campaign` over the m7 replay: exit code, stdout and the store it wrote."""

    exit_code: int
    output: str
    stdout: str
    location: StoreLocation

    @property
    def store(self) -> Path:
        """The store's directory (`--store`)."""
        return self.location.root


def run_quota50_cli(root: Path, dsn: str) -> CliCampaign:
    """Run `alpha-nodes campaign` over the m7 replay with a quota (50) far beyond the universe.

    The campaign ends `exhausted` with a shortfall per stratum; shared by the CLI and the m7 tests.
    """
    from alpha_nodes.cli import main  # deferred: the CLI imports the whole app

    with offline_replay() as (_, clock), pytest.MonkeyPatch.context() as mp:
        mp.chdir(tempfile.mkdtemp(prefix="cwd", dir=root))  # the CLI loads ./.env: never a real key
        location = location_for(root / "cli_store", dsn)
        set_store_env(mp, location)  # the CLI resolves the databases from the settings
        env = Campaign(location, clock, ScriptedModel())
        _CLI_SERVICES.clear()
        _CLI_SERVICES["profiles"] = env.profiles
        raw = env.config(quota=50).model_dump(mode="json", exclude_none=True)
        raw["services"] = f"{__name__}:cli_services"
        config = root / "shortfall.yaml"
        config.write_text(yaml.safe_dump(raw))
        out = CliRunner().invoke(main, ["campaign", str(config), "--store", str(location.root)])
        return CliCampaign(exit_code=out.exit_code, output=out.output, stdout=out.stdout, location=location)
