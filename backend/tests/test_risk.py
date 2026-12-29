import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.ml.risk import categorize


def test_limits_belong_to_the_higher_category():
    result = categorize([0, 0.2999, 0.30, 0.6999, 0.70, 1], medium_from=0.30, high_from=0.70)
    assert result.tolist() == ["Low", "Low", "Medium", "Medium", "High", "High"]


def test_limits_can_be_changed():
    assert categorize([0.25], medium_from=0.1, high_from=0.2).tolist() == ["High"]


@pytest.mark.parametrize("wrong", [-0.1, 1.1, float("nan")])
def test_impossible_probabilities_are_rejected(wrong):
    with pytest.raises(ValueError, match="between 0 and 1"):
        categorize([0.5, wrong], medium_from=0.3, high_from=0.7)


def test_settings_reject_limits_in_the_wrong_order():
    with pytest.raises(ValidationError, match="risk_medium_from"):
        Settings(risk_medium_from=0.8, risk_high_from=0.7, _env_file=None)
