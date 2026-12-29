"""The three model tasks: train and save, evaluate on unseen customers, score a file."""

import json
import logging
from importlib.metadata import version
from pathlib import Path

import pandas as pd

from app.core.config import Settings
from app.ml import evaluation, schema, training
from app.ml.cleaning import clean
from app.ml.explain import ChurnExplainer, global_importance, sample_background
from app.ml.ingestion import raise_on_errors, read_customer_csv, validate
from app.ml.model_report import write_report
from app.ml.predictor import ChurnPredictor
from app.ml.registry import SavedModel, file_fingerprint, load_model, save_model
from app.ml.risk import RiskCategory, categorize

logger = logging.getLogger(__name__)

TEST_RESULTS_FILE = "test_results.json"
COST_RATIOS = (1, 2, 3, 5, 10)


def train_and_save(settings: Settings) -> SavedModel:
    """Choose and fit a model from training customers. The test file is never opened here."""
    train_path = settings.processed_dir / "train.csv"
    frame = pd.read_csv(train_path)
    outcome = frame[schema.TARGET]
    options = {"seed": settings.random_seed, "jobs": settings.parallel_jobs}

    candidates = training.build_candidates(settings.random_seed, float(outcome.mean()))
    tuned = []
    for candidate in candidates:
        result = training.tune(candidate, frame, outcome, **options)
        logger.info("%s: PR-AUC %.4f", result.label, result.mean)
        tuned.append(result)
    chosen = training.choose_model(tuned)
    chosen_candidate = next(c for c in candidates if c.label == chosen.label)
    logger.info("Chosen: %s", chosen.label)

    calibration, model, probability, calibration_quality = training.choose_calibration(
        chosen, frame, outcome, **options
    )
    costs = _costs(outcome, probability, settings.cost_missed_churner, settings)
    threshold = float(costs.idxmin())

    background = sample_background(model, frame, settings.random_seed)
    contributions, _ = ChurnExplainer(model, background).contributions(frame)

    details = {
        "algorithm": chosen.label,
        "options": chosen.best_options,
        "calibration": calibration,
        "threshold": threshold,
        "costs": {
            "missed_churner": settings.cost_missed_churner,
            "unneeded_contact": settings.cost_unneeded_contact,
        },
        "random_seed": settings.random_seed,
        "training_rows": len(frame),
        "training_churn_rate": float(outcome.mean()),
        "training_data_sha256": file_fingerprint(train_path),
        "libraries": {n: version(n) for n in ("scikit-learn", "xgboost", "shap", "pandas")},
        "cross_validation": {
            "models": {
                m.label: {
                    "pr_auc_mean": m.mean,
                    "pr_auc_standard_error": m.standard_error,
                    "options": m.best_options,
                    **evaluation.ranking_metrics(outcome, m.out_of_fold),
                    **evaluation.decision_metrics(
                        outcome,
                        m.out_of_fold,
                        float(
                            _costs(
                                outcome, m.out_of_fold, settings.cost_missed_churner, settings
                            ).idxmin()
                        ),
                    ),
                }
                for m in tuned
            },
            "feature_choices": training.compare_feature_choices(frame, outcome, **options),
            "price_explained_by_services": training.price_explained_by_services(frame),
            "class_weighting": training.compare_class_weighting(
                chosen, chosen_candidate, frame, outcome, **options
            ),
            "calibration": calibration_quality,
            "decision": evaluation.decision_metrics(outcome, probability, threshold),
            "threshold_by_cost_ratio": {
                str(ratio): float(
                    _costs(
                        outcome, probability, ratio * settings.cost_unneeded_contact, settings
                    ).idxmin()
                )
                for ratio in COST_RATIOS
            },
            "groups": {
                name: evaluation.metrics_by_group(
                    outcome, probability, threshold, frame[name]
                ).to_dict(orient="index")
                for name in ("gender", "senior_citizen")
            },
        },
        "importance": global_importance(contributions).to_dict(),
    }
    saved = save_model(settings.models_dir, model, background, details)

    write_report(
        settings.model_report_dir,
        saved.metadata,
        outcome=outcome.to_numpy(),
        scores={m.label: m.out_of_fold for m in tuned},
        probability=probability,
        costs=costs,
        contributions=contributions,
        customers=frame,
    )
    logger.info("Saved %s", saved.folder)
    return saved


def evaluate_on_test(settings: Settings) -> dict:
    """Final exam on customers that played no part in any choice."""
    saved = load_model(settings.models_dir)
    frame = pd.read_csv(settings.processed_dir / "test.csv")
    outcome = frame[schema.TARGET]
    probability = saved.model.predict_proba(frame)[:, 1]
    threshold = saved.metadata["threshold"]
    category = categorize(
        probability, medium_from=settings.risk_medium_from, high_from=settings.risk_high_from
    )

    results = {
        "rows": len(frame),
        "churn_rate": float(outcome.mean()),
        "metrics": evaluation.ranking_metrics(outcome, probability)
        | evaluation.decision_metrics(outcome, probability, threshold)
        | {"calibration_error": evaluation.calibration_error(outcome, probability)},
        "intervals": evaluation.bootstrap_intervals(
            outcome, probability, threshold, seed=settings.random_seed
        ),
        "risk_categories": {
            name.value: {
                "customers": int((category == name).sum()),
                "observed_churn": (
                    float(outcome[category == name].mean()) if (category == name).any() else None
                ),
            }
            for name in RiskCategory
        },
        "calibration": evaluation.calibration_table(outcome, probability).to_dict(orient="list"),
    }
    text = json.dumps(results, indent=2)
    (saved.folder / TEST_RESULTS_FILE).write_text(text, encoding="utf-8")
    write_report(settings.model_report_dir, saved.metadata, test_results=results)
    logger.info("Test PR-AUC %.4f for %s", results["metrics"]["pr_auc"], saved.metadata["version"])
    return results


def score_file(settings: Settings, source: Path, destination: Path) -> pd.DataFrame:
    """Validate, clean and score a CSV of customers. The Churn column is not needed."""
    raw = read_customer_csv(source)
    raise_on_errors(validate(raw, require_target=False))
    customers, _ = clean(raw)

    predictor = ChurnPredictor.load(settings)
    result = predictor.predict(customers)
    result["main_factors"] = [
        "; ".join(f"{f.feature}={f.value} ({f.direction} risk)" for f in factors)
        for factors in predictor.explain(customers)
    ]
    result = result.sort_values("churn_probability", ascending=False)
    destination.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(destination, index=False)
    logger.info("Scored %d customers to %s", len(result), destination)
    return result


def _costs(
    outcome: pd.Series, probability: pd.Series, missed: float, settings: Settings
) -> pd.Series:
    return evaluation.cost_by_threshold(
        outcome, probability, missed=missed, unneeded=settings.cost_unneeded_contact
    )
