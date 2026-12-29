"""The rules that turn a prediction into suggested actions and a draft message.

The same score always gives the same advice, and only what is listed here can be offered.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from decimal import Decimal

from app.models import CustomerPrediction

MAX_ACTIONS = 3
NEW_CUSTOMER_MONTHS = 12


@dataclass(frozen=True)
class Action:
    code: str
    title: str
    reason: str


@dataclass(frozen=True)
class Draft:
    summary: str
    actions: list[Action]
    subject: str
    message: str

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Rule:
    feature: str
    applies: Callable[[dict], bool]
    action: Action
    sentence: str  # what the message says about it


def _is(feature: str, value: str) -> Callable[[dict], bool]:
    return lambda inputs: inputs.get(feature) == value


def _missing_addon(feature: str) -> Callable[[dict], bool]:
    """Without internet, an internet add-on cannot be offered."""
    return lambda inputs: (
        inputs.get(feature) == "No" and inputs.get("internet_service") in ("DSL", "Fiber optic")
    )


def _is_new(inputs: dict) -> bool:
    months = inputs.get("tenure_months")
    return months is not None and months <= NEW_CUSTOMER_MONTHS


RULES = [
    Rule(
        "contract",
        _is("contract", "Month-to-month"),
        Action("longer_contract", "Offer a longer contract", "Pays month to month"),
        "We can show you our longer contracts, in case one suits you better than paying "
        "month to month.",
    ),
    Rule(
        "tenure_months",
        _is_new,
        Action("welcome_call", "Book a welcome call", "Joined within the last year"),
        "We would like to check that everything is set up the way you want it.",
    ),
    Rule(
        "internet_service",
        _is("internet_service", "Fiber optic"),
        Action("connection_check", "Check the connection quality", "Has fiber optic internet"),
        "We can check your fiber connection with you and look into any problem you have noticed.",
    ),
    Rule(
        "tech_support",
        _missing_addon("tech_support"),
        Action("tech_support", "Introduce technical support", "Has no technical support"),
        "We can also explain how our technical support works.",
    ),
    Rule(
        "online_security",
        _missing_addon("online_security"),
        Action("online_security", "Introduce online security", "Has no online security"),
        "If you would like extra protection online, we can explain our online security service.",
    ),
    Rule(
        "payment_method",
        _is("payment_method", "Electronic check"),
        Action("automatic_payment", "Suggest automatic payment", "Pays by electronic check"),
        "If you prefer not to think about bills, we can help you set up automatic payment.",
    ),
]
CHECK_IN = Rule(
    "",
    lambda _: True,
    Action("check_in", "Have a short check-in call", "No single reason stands out"),
    "We would like to hear how things are going and whether we can help with anything.",
)


def choose_rules(prediction: CustomerPrediction) -> list[Rule]:
    """Rules whose feature raised this customer's score, strongest first."""
    if not prediction.contact_recommended:
        return [CHECK_IN]
    effect = prediction.contributions
    fitting = [
        rule
        for rule in RULES
        if effect.get(rule.feature, 0) > 0 and rule.applies(prediction.input_features)
    ]
    fitting.sort(key=lambda rule: -effect[rule.feature])
    return fitting[:MAX_ACTIONS] or [CHECK_IN]


def draft(prediction: CustomerPrediction) -> Draft:
    rules = choose_rules(prediction)
    paragraphs = [
        "Hello,",
        "Thank you for being our customer. " + " ".join(rule.sentence for rule in rules),
        "When would be a good time to talk?",
        "Your customer success team",
    ]
    return Draft(
        summary=_summary(prediction),
        actions=[rule.action for rule in rules],
        subject="Can we help you get more from your service?",
        message="\n\n".join(paragraphs),
    )


def _summary(prediction: CustomerPrediction) -> str:
    loss = expected_loss(prediction.churn_probability, prediction.monthly_charges_at_scoring)
    text = (
        f"{prediction.risk_category} risk: {prediction.churn_probability:.0%} chance of leaving. "
        f"Expected monthly loss ${loss}."
    )
    if not prediction.contact_recommended:
        text += " The model does not advise contact at this level, so a light check-in is enough."
    return text


def expected_loss(probability: float, monthly_charges: Decimal) -> Decimal:
    return (Decimal(str(probability)) * monthly_charges).quantize(Decimal("0.01"))
