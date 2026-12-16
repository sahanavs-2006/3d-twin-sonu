import numpy as np
from typing import Dict, Any, List, Tuple
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split, StratifiedKFold
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    precision_recall_fscore_support,
    confusion_matrix,
    roc_auc_score,
)

CATEGORY_HAZARD_WEIGHTS = {
    "gas": 0.98,
    "electrical": 0.95,
    "water": 0.65,
    "drainage": 0.55,
}

CLASS_LABELS = ["Low", "Medium", "High"]


def compute_rule_based_score(
    hazard_weight: float,
    nominal_distance_m: float,
    depth_ratio: float,
    horizontal_unc_m: float,
    vertical_unc_m: float,
    confidence_score: float,
    diameter_mm: float = 200.0,
) -> float:
    """Deterministic engineering rule-based baseline score in [5.0, 99.0]."""
    proximity_factor = max(0.0, min(1.0, 1.0 - (nominal_distance_m / 3.0)))
    depth_factor = max(0.0, min(1.0, depth_ratio / 1.5))
    unc_factor = max(0.0, min(1.0, (horizontal_unc_m + vertical_unc_m) / 1.5))
    conf_inverse = max(0.0, 1.0 - confidence_score)

    rule_score = (
        hazard_weight
        * (
            0.35 * proximity_factor
            + 0.25 * depth_factor
            + 0.20 * unc_factor
            + 0.10 * min(1.0, diameter_mm / 600.0)
            + 0.10 * conf_inverse
        )
        * 100.0
    )
    return round(max(5.0, min(99.0, rule_score)), 1)


def _rule_score_to_class(score: float) -> int:
    if score >= 60.0:
        return 2
    if score >= 35.0:
        return 1
    return 0


def _rule_score_to_proba(score: float) -> List[float]:
    """Smooth probability proxy from rule score for ROC-AUC evaluation."""
    s = np.clip(score / 100.0, 0.0, 1.0)
    p_low = max(0.001, float(np.exp(-((s - 0.18) ** 2) / 0.04)))
    p_med = max(0.001, float(np.exp(-((s - 0.475) ** 2) / 0.03)))
    p_high = max(0.001, float(np.exp(-((s - 0.80) ** 2) / 0.05)))
    total = p_low + p_med + p_high
    return [p_low / total, p_med / total, p_high / total]


class RiskPredictionEngine:
    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rf_model = RandomForestClassifier(
            n_estimators=120, max_depth=6, random_state=seed
        )
        self.gb_model = GradientBoostingClassifier(
            n_estimators=100, max_depth=4, random_state=seed
        )
        self.lr_model = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, random_state=seed)),
            ]
        )
        self.feature_names = [
            "Utility Hazard Severity",
            "Distance to Trench (m)",
            "Depth Penetration Ratio",
            "Horizontal Uncertainty (m)",
            "Vertical Uncertainty (m)",
            "Data Confidence Score",
            "Pipe Diameter (mm)",
            "Nearby Utility Density",
        ]
        self.is_trained = False
        self._train_models()

    def _generate_calibrated_synthetic_scenarios(
        self, n_samples: int = 1600
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Generates calibrated excavation risk scenarios based on civil engineering
        first principles and urban excavation strike physics using quantile thresholds
        with Gaussian noise so all three risk classes are well-represented and non-trivial.
        """
        rng = np.random.default_rng(self.seed)
        hazards = rng.choice([0.55, 0.65, 0.95, 0.98], size=n_samples)
        distances = rng.exponential(1.4, size=n_samples)
        depth_ratios = rng.uniform(0.25, 2.2, size=n_samples)
        horiz_unc = rng.uniform(0.05, 1.3, size=n_samples)
        vert_unc = rng.uniform(0.04, 0.7, size=n_samples)
        conf_scores = rng.uniform(0.4, 0.98, size=n_samples)
        diameters = rng.choice([65, 110, 150, 200, 300, 450, 600, 900], size=n_samples)
        nearby_counts = rng.integers(1, 7, size=n_samples)

        X = np.column_stack(
            [
                hazards,
                distances,
                depth_ratios,
                horiz_unc,
                vert_unc,
                conf_scores,
                diameters,
                nearby_counts,
            ]
        )

        risk_index = (
            (hazards * 26.0)
            + (np.maximum(0.0, 3.5 - distances) * 16.0)
            + (np.clip(depth_ratios, 0.0, 2.0) * 14.0)
            + ((horiz_unc + vert_unc) * 11.0)
            + ((1.0 - conf_scores) * 14.0)
            + (np.clip(diameters / 300.0, 0.0, 2.0) * 4.0)
            + (nearby_counts * 1.5)
        )

        # Add Gaussian noise before quantile thresholding so task is not trivially separable
        noisy_risk_index = risk_index + rng.normal(0.0, 4.0, size=n_samples)
        q35, q75 = np.quantile(noisy_risk_index, [0.35, 0.75])

        y = np.zeros(n_samples, dtype=int)
        y[noisy_risk_index >= q75] = 2  # ~25% High Risk
        y[(noisy_risk_index >= q35) & (noisy_risk_index < q75)] = 1  # ~40% Medium Risk
        y[noisy_risk_index < q35] = 0  # ~35% Low Risk

        return X, y

    def _compute_metrics_dict(
        self,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        y_proba: np.ndarray,
        cv_acc_scores: List[float],
        cv_f1_scores: List[float],
    ) -> Dict[str, Any]:
        acc = accuracy_score(y_true, y_pred)
        prec_macro = precision_score(y_true, y_pred, average="macro", zero_division=0)
        rec_macro = recall_score(y_true, y_pred, average="macro", zero_division=0)
        f1_macro = f1_score(y_true, y_pred, average="macro", zero_division=0)
        roc_auc = roc_auc_score(
            y_true, y_proba, multi_class="ovr", labels=[0, 1, 2]
        )
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2]).tolist()

        p_cls, r_cls, f_cls, sup_cls = precision_recall_fscore_support(
            y_true, y_pred, labels=[0, 1, 2], zero_division=0
        )
        per_class = {
            CLASS_LABELS[i]: {
                "precision": round(float(p_cls[i]), 4),
                "recall": round(float(r_cls[i]), 4),
                "f1_score": round(float(f_cls[i]), 4),
                "support": int(sup_cls[i]),
            }
            for i in range(3)
        }

        return {
            "accuracy": round(float(acc), 4),
            "precision": round(float(prec_macro), 4),
            "recall": round(float(rec_macro), 4),
            "f1_score": round(float(f1_macro), 4),
            "roc_auc": round(float(roc_auc), 4),
            "confusion_matrix": cm,
            "per_class": per_class,
            "cv_mean": round(float(np.mean(cv_acc_scores)), 4),
            "cv_std": round(float(np.std(cv_acc_scores)), 4),
            "cv_f1_mean": round(float(np.mean(cv_f1_scores)), 4),
            "cv_f1_std": round(float(np.std(cv_f1_scores)), 4),
        }

    def _train_models(self):
        X, y = self._generate_calibrated_synthetic_scenarios(n_samples=1600)
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.25, stratify=y, random_state=self.seed
        )
        self.n_train = int(len(X_train))
        self.n_test = int(len(X_test))
        self.feature_means = np.mean(X_train, axis=0)

        counts = {
            CLASS_LABELS[i]: int(np.sum(y == i)) for i in range(3)
        }
        total = len(y)
        self.class_distribution = {
            label: {
                "count": cnt,
                "percentage": round(cnt / total * 100.0, 1),
            }
            for label, cnt in counts.items()
        }

        self.rf_model.fit(X_train, y_train)
        self.gb_model.fit(X_train, y_train)
        self.lr_model.fit(X_train, y_train)
        self.is_trained = True

        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=self.seed)

        self.benchmarks: Dict[str, Any] = {}
        model_specs = [
            ("Random Forest (Ensemble)", self.rf_model, lambda: RandomForestClassifier(n_estimators=120, max_depth=6, random_state=self.seed)),
            ("Gradient Boosting", self.gb_model, lambda: GradientBoostingClassifier(n_estimators=100, max_depth=4, random_state=self.seed)),
            ("Logistic Regression (Linear Baseline)", self.lr_model, lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, random_state=self.seed))])),
        ]

        for name, fitted_model, factory in model_specs:
            y_pred = fitted_model.predict(X_test)
            y_proba = fitted_model.predict_proba(X_test)

            cv_accs: List[float] = []
            cv_f1s: List[float] = []
            for tr_idx, val_idx in skf.split(X, y):
                fold_model = factory()
                fold_model.fit(X[tr_idx], y[tr_idx])
                fold_pred = fold_model.predict(X[val_idx])
                cv_accs.append(accuracy_score(y[val_idx], fold_pred))
                cv_f1s.append(f1_score(y[val_idx], fold_pred, average="macro", zero_division=0))

            self.benchmarks[name] = self._compute_metrics_dict(
                y_test, y_pred, y_proba, cv_accs, cv_f1s
            )

        # Rule-Based Engineering Baseline on X_test and 5-fold CV
        def _eval_rule(X_arr: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
            preds = []
            probas = []
            for row in X_arr:
                s = compute_rule_based_score(
                    hazard_weight=float(row[0]),
                    nominal_distance_m=float(row[1]),
                    depth_ratio=float(row[2]),
                    horizontal_unc_m=float(row[3]),
                    vertical_unc_m=float(row[4]),
                    confidence_score=float(row[5]),
                    diameter_mm=float(row[6]),
                )
                preds.append(_rule_score_to_class(s))
                probas.append(_rule_score_to_proba(s))
            return np.array(preds, dtype=int), np.array(probas, dtype=float)

        rule_pred_test, rule_proba_test = _eval_rule(X_test)
        rule_cv_accs: List[float] = []
        rule_cv_f1s: List[float] = []
        for _, val_idx in skf.split(X, y):
            fp, _ = _eval_rule(X[val_idx])
            rule_cv_accs.append(accuracy_score(y[val_idx], fp))
            rule_cv_f1s.append(f1_score(y[val_idx], fp, average="macro", zero_division=0))

        self.benchmarks["Rule-Based Baseline (Deterministic)"] = self._compute_metrics_dict(
            y_test, rule_pred_test, rule_proba_test, rule_cv_accs, rule_cv_f1s
        )

        importances = self.rf_model.feature_importances_
        self.feature_importance = [
            {
                "feature": name,
                "importance": round(float(imp), 4),
                "percentage": round(float(imp) * 100, 1),
            }
            for name, imp in sorted(
                zip(self.feature_names, importances), key=lambda x: x[1], reverse=True
            )
        ]

    def predict_risk(
        self,
        utility_category: str,
        nominal_distance_m: float,
        excavation_depth_m: float,
        utility_depth_m: float,
        horizontal_unc_m: float,
        vertical_unc_m: float,
        confidence_score: float,
        diameter_mm: float = 200.0,
        nearby_utilities_count: int = 3,
    ) -> Dict[str, Any]:
        """
        Executes both Rule-Based Engineering Baseline and ML Ensemble Risk Assessment
        with real perturbation-based local feature attributions.
        """
        cat = utility_category.lower()
        hazard_weight = CATEGORY_HAZARD_WEIGHTS.get(cat, 0.65)
        depth_ratio = excavation_depth_m / max(0.2, utility_depth_m)

        rule_score = compute_rule_based_score(
            hazard_weight=hazard_weight,
            nominal_distance_m=nominal_distance_m,
            depth_ratio=depth_ratio,
            horizontal_unc_m=horizontal_unc_m,
            vertical_unc_m=vertical_unc_m,
            confidence_score=confidence_score,
            diameter_mm=diameter_mm,
        )

        feature_vector = np.array(
            [
                [
                    hazard_weight,
                    nominal_distance_m,
                    depth_ratio,
                    horizontal_unc_m,
                    vertical_unc_m,
                    confidence_score,
                    diameter_mm,
                    nearby_utilities_count,
                ]
            ],
            dtype=float,
        )

        raw_proba = self.rf_model.predict_proba(feature_vector)[0]
        proba_map = {0: 0.0, 1: 0.0, 2: 0.0}
        for cls_idx, cls_label in enumerate(self.rf_model.classes_):
            proba_map[int(cls_label)] = float(raw_proba[cls_idx])

        ml_score = 100.0 * (0.5 * proba_map[1] + 1.0 * proba_map[2])
        risk_score = round(0.5 * ml_score + 0.5 * rule_score, 1)

        if risk_score >= 60.0:
            predicted_class = "High"
        elif risk_score >= 35.0:
            predicted_class = "Medium"
        else:
            predicted_class = "Low"

        # Real perturbation-based local explainability: P_high(original) - P_high(replaced with training mean)
        p_high_orig = proba_map[2]
        local_contributions = []
        for idx, fname in enumerate(self.feature_names):
            perturbed = feature_vector.copy()
            perturbed[0, idx] = self.feature_means[idx]
            p_repl_arr = self.rf_model.predict_proba(perturbed)[0]
            p_high_repl = 0.0
            for cls_idx, cls_label in enumerate(self.rf_model.classes_):
                if int(cls_label) == 2:
                    p_high_repl = float(p_repl_arr[cls_idx])
                    break
            diff_pp = round((p_high_orig - p_high_repl) * 100.0, 2)
            effect = "Increase" if diff_pp > 0.05 else ("Decrease" if diff_pp < -0.05 else "Neutral")
            local_contributions.append(
                {
                    "feature": fname,
                    "contribution": diff_pp,
                    "effect": effect,
                }
            )

        local_contributions.sort(key=lambda x: abs(x["contribution"]), reverse=True)

        return {
            "predicted_risk_level": predicted_class,
            "risk_score": risk_score,
            "probabilities": {
                "low": round(proba_map[0], 3),
                "medium": round(proba_map[1], 3),
                "high": round(proba_map[2], 3),
            },
            "rule_based_baseline_score": rule_score,
            "ml_confidence": round(float(np.max(raw_proba)), 3),
            "model_version": "RandomForest-v2.4-Calibrated",
            "local_explainability": local_contributions,
            "engineering_risk_verdict": (
                "CRITICAL: Immediate work suspension and field potholing mandatory"
                if predicted_class == "High"
                else "CAUTION: Controlled excavation with hand digging required"
                if predicted_class == "Medium"
                else "ACCEPTABLE: Standard safety monitoring permissible"
            ),
        }

    def get_benchmarks(self) -> Dict[str, Any]:
        return {
            "models": self.benchmarks,
            "feature_importance": self.feature_importance,
            "class_distribution": self.class_distribution,
            "n_train": self.n_train,
            "n_test": self.n_test,
            "seed": self.seed,
            "labels": CLASS_LABELS,
        }


# Global singleton
risk_engine = RiskPredictionEngine()
