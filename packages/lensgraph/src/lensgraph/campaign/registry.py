"""Campaign registry: name -> Population / DossierPolicy class (see documentation/design/core/campaigns.md, Campaigns).

Unknown names and bad params raise `ParamsError` when a campaign loads, so typos never pass silently.
"""

from pydantic import ValidationError

from ..graph import ParamsError
from .models import RegisteredRef
from .policies import DossierPolicy, EvidenceFloor, LensGate, MetricGate, NodePolicy
from .population import Population


class CampaignRegistry:
    """Registered populations and policies, instantiated from `RegisteredRef`s."""

    def __init__(self) -> None:
        self._populations: dict[str, type[Population]] = {}
        self._policies: dict[str, type[DossierPolicy | NodePolicy]] = {}

    def register_population(self, cls: type[Population]) -> None:
        """Register `cls` under `cls.name`; ValueError if taken."""
        if cls.name in self._populations:
            raise ValueError(f"population {cls.name!r} is already registered")
        self._populations[cls.name] = cls

    def register_policy(self, cls: type[DossierPolicy | NodePolicy]) -> None:
        """Register `cls` under `cls.name`; ValueError if taken."""
        if cls.name in self._policies:
            raise ValueError(f"policy {cls.name!r} is already registered")
        self._policies[cls.name] = cls

    def population(self, ref: RegisteredRef) -> Population:
        """Instantiate the population `ref` names; ParamsError for an unknown name or bad params."""
        return _build("population", self._populations, ref)

    def policy(self, ref: RegisteredRef) -> DossierPolicy | NodePolicy:
        """Instantiate the policy `ref` names; ParamsError for an unknown name or bad params."""
        return _build("policy", self._policies, ref)


def _build[T: Population | DossierPolicy | NodePolicy](kind: str, classes: dict[str, type[T]], ref: RegisteredRef) -> T:
    """Look up `ref.name` and validate its params into an instance."""
    cls = classes.get(ref.name)
    if cls is None:
        raise ParamsError(f"unknown {kind} {ref.name!r}; known: {sorted(classes)}")
    try:
        return cls(**ref.params)
    except ValidationError as exc:
        raise ParamsError(f"invalid params for {kind} {ref.name!r}: {exc}") from exc


def default_campaign_registry() -> CampaignRegistry:
    """A registry with the generic built-in policies (`EvidenceFloor`, `LensGate`, `MetricGate`) registered."""
    reg = CampaignRegistry()
    reg.register_policy(EvidenceFloor)
    reg.register_policy(LensGate)
    reg.register_policy(MetricGate)
    return reg
