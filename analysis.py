"""Reproduce the SDG 4 survey analysis and export aggregate tables and figures."""

from __future__ import annotations

import argparse
import hashlib
import json
from io import BytesIO
from itertools import combinations
from math import erfc, exp, sqrt
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile

import numpy as np
import pandas as pd
from scipy import stats

from figures import write_figures

DATA_NAME = "Students_Performance_data_set.xlsx"
DATASET_ZIP = "https://data.mendeley.com/public-api/zip/dc3797vf3t/download/1"
DATASET_SHA256 = "04ebaf9f3a047afe96d9bff22dbe65b2a320e6395f230032735495e7e58277cf"
SHEET_NAME = "Students_Performance_data_set"
SOURCE_COLUMNS = {
    "How many hour do you study daily?": "study_hours",
    "Average attendance on class": "attendance_pct",
    "What is your current CGPA?": "cgpa",
    "How many Credit did you have completed?": "completed_credits",
    "Current Semester": "semester",
}
VARIABLES = ["study_hours", "attendance_pct", "cgpa"]
GROUPS = ["0–2 h", "3–4 h", "5+ h"]
SEED = 4033
ALPHA = 0.05
PERMUTATIONS = 49_999
BOOTSTRAPS = 5_000


def download_workbook(destination: Path) -> None:
    """Download the published version 1 workbook without extracting ZIP paths."""
    request = Request(DATASET_ZIP, headers={"User-Agent": "KIE4033-SDG4/1.0"})
    with urlopen(request, timeout=45) as response:
        archive_bytes = response.read()

    with ZipFile(BytesIO(archive_bytes)) as archive:
        matches = [
            name for name in archive.namelist()
            if PurePosixPath(name).name == DATA_NAME
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected one {DATA_NAME} in the publisher download.")
        workbook = archive.read(matches[0])

    if hashlib.sha256(workbook).hexdigest() != DATASET_SHA256:
        raise ValueError("The publisher workbook differs from the cited version 1 file.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".download-", dir=destination.parent) as folder:
        staged = Path(folder) / destination.name
        staged.write_bytes(workbook)
        staged.replace(destination)


def read_workbook(path: Path) -> tuple[pd.DataFrame, dict]:
    """Keep one row per source response and audit numeric conversion."""
    workbook = path.read_bytes()
    raw = pd.read_excel(
        BytesIO(workbook), sheet_name=SHEET_NAME, engine="openpyxl", dtype=object
    )
    raw.columns = raw.columns.str.strip()
    missing_columns = SOURCE_COLUMNS.keys() - set(raw.columns)
    if missing_columns:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing_columns))}")

    original = raw[list(SOURCE_COLUMNS)].rename(columns=SOURCE_COLUMNS)
    clean = original.apply(pd.to_numeric, errors="coerce")

    # The survey contains one interval; the primary analysis needs a point value.
    bounds = original["attendance_pct"].astype("string").str.extract(
        r"^\s*(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*$"
    ).astype(float)
    interval = bounds[0].ge(0) & bounds[1].le(100) & bounds[0].le(bounds[1])
    clean["attendance_midpoint_pct"] = clean["attendance_pct"].where(
        ~interval, bounds.mean(axis=1)
    )

    for variable, lower, upper in (
        ("study_hours", 0, 24),
        ("attendance_pct", 0, 100),
        ("cgpa", 0, 4),
    ):
        numeric = clean[variable]
        invalid = numeric.notna() & ~numeric.between(lower, upper)
        if invalid.any():
            raise ValueError(f"{variable} has {int(invalid.sum())} values outside its scale.")
    hours = clean["study_hours"].dropna()
    if hours.mod(1).ne(0).any():
        raise ValueError("The study-time groups are defined for whole hours per day.")

    clean["study_group"] = pd.cut(
        clean["study_hours"], bins=[-1, 2, 4, 24], labels=GROUPS
    )
    gpa_zero = clean["cgpa"].eq(0)
    no_credit = clean["completed_credits"].eq(0)
    audit = {
        "workbook_sha256": hashlib.sha256(workbook).hexdigest(),
        "raw_rows": len(raw),
        "raw_columns": len(raw.columns),
        "blank_cells": int(raw.isna().sum().sum()),
        "blank_columns": {
            name: int(number) for name, number in raw.isna().sum().items() if number
        },
        "duplicate_rows": int(raw.duplicated().sum()),
        "unavailable_numeric_values": {
            variable: int(clean[variable].isna().sum()) for variable in VARIABLES
        },
        "numeric_text_values": {
            variable: int((original[variable].map(lambda v: isinstance(v, str))
                           & clean[variable].notna()).sum()) for variable in VARIABLES
        },
        "attendance_interval_values": original.loc[interval, "attendance_pct"].tolist(),
        "attendance_100": int(clean["attendance_pct"].eq(100).sum()),
        "cgpa_zero": int(gpa_zero.sum()),
        "first_semester_cgpa_zero": int((gpa_zero & clean["semester"].eq(1)).sum()),
        "zero_cgpa_and_credits": int((gpa_zero & no_credit).sum()),
        "most_common_cgpa": float(clean["cgpa"].mode().iloc[0]),
        "most_common_cgpa_count": int(clean["cgpa"].eq(clean["cgpa"].mode().iloc[0]).sum()),
    }
    return clean, audit


def describe(values: pd.Series) -> dict:
    """Compute statistics on available values in the column."""
    q1, q3 = values.quantile([0.25, 0.75])
    return {
        "n": int(values.count()),
        "mean": float(values.mean()),
        "sd": float(values.std()),
        "min": float(values.min()),
        "q1": float(q1),
        "median": float(values.median()),
        "q3": float(q3),
        "max": float(values.max()),
    }


def holm_adjust(p_values: list[float]) -> list[float]:
    order = np.argsort(p_values)
    sorted_p = np.asarray(p_values)[order]
    scales = np.arange(len(p_values), 0, -1)
    adjusted = np.empty(len(p_values))
    adjusted[order] = np.minimum(1.0, np.maximum.accumulate(sorted_p * scales))
    return adjusted.tolist()


def study_time_test(data: pd.DataFrame) -> dict:
    sample = data.dropna(subset=["study_group", "cgpa"])
    if sample["study_group"].nunique() != len(GROUPS):
        raise ValueError("The analysis requires observations in all three study-time groups.")

    # Average ranks and their sample variance incorporate the tie correction.
    ranks = sample["cgpa"].rank(method="average")
    rank_groups = ranks.groupby(sample["study_group"], observed=True)
    sizes = rank_groups.size()
    means = rank_groups.mean()
    rank_variance = float(ranks.var())
    if rank_variance == 0:
        raise ValueError("The sample has no CGPA variation.")

    h = float((sizes * (means - ranks.mean()) ** 2).sum() / rank_variance)
    df = len(GROUPS) - 1
    # For the three planned groups, the chi-square(df=2) survival function is exact.
    p = exp(-h / 2)
    eta_h_squared = max(0.0, (h - df) / (len(sample) - len(GROUPS)))

    contrasts = []
    if p < ALPHA:
        for first, second in combinations(GROUPS, 2):
            difference = means[second] - means[first]
            se = sqrt(rank_variance * (1 / sizes[first] + 1 / sizes[second]))
            z = float(difference / se)
            contrasts.append({"first": first, "second": second, "z": z,
                              "p_unadjusted": erfc(abs(z) / sqrt(2))})
        adjusted = holm_adjust([row["p_unadjusted"] for row in contrasts])
        for row, p_holm in zip(contrasts, adjusted):
            row["p_holm"] = p_holm

    return {
        "n": len(sample),
        "h": h,
        "df": df,
        "p": p,
        "eta_h_squared": eta_h_squared,
        "dunn_holm": contrasts,
    }


def study_time_means(data: pd.DataFrame) -> dict:
    """Compare group means and record the assumptions behind the F tests."""
    sample = data.dropna(subset=["study_group", "cgpa"])
    grouped = sample.groupby("study_group", observed=True)["cgpa"]
    samples = [grouped.get_group(label).to_numpy() for label in GROUPS]
    classic = stats.f_oneway(*samples)
    welch = stats.f_oneway(*samples, equal_var=False)
    variance_check = stats.levene(*samples, center="median")
    grand_mean = float(sample["cgpa"].mean())
    ss_between = sum(len(group) * (group.mean() - grand_mean) ** 2 for group in samples)
    ss_total = float(((sample["cgpa"] - grand_mean) ** 2).sum())
    normality = []
    for label, group in zip(GROUPS, samples):
        result = stats.shapiro(group)
        normality.append({"group": label, "n": len(group), "w": float(result.statistic),
                          "p": float(result.pvalue)})
    return {
        "n": len(sample), "df_between": len(GROUPS) - 1,
        "df_within": len(sample) - len(GROUPS),
        "f": float(classic.statistic), "p": float(classic.pvalue),
        "eta_squared": float(ss_between / ss_total),
        "welch_f": float(welch.statistic), "welch_p": float(welch.pvalue),
        "brown_forsythe_f": float(variance_check.statistic),
        "brown_forsythe_p": float(variance_check.pvalue),
        "shapiro_wilk": normality,
    }


def attendance_linear(data: pd.DataFrame, *, column: str = "attendance_pct",
                      bootstrap: bool = False) -> dict:
    """Estimate Pearson's r with conventional and permutation inference."""
    paired = data[[column, "cgpa"]].dropna()
    x, y = paired.to_numpy().T
    pearson = stats.pearsonr(x, y)
    a, b = x - x.mean(), y - y.mean()
    denominator = np.linalg.norm(a) * np.linalg.norm(b)
    threshold = abs(a @ b) - 1e-12 * denominator
    rng = np.random.default_rng(SEED)
    extreme = sum(
        abs(a @ rng.permutation(b)) >= threshold for _ in range(PERMUTATIONS)
    )
    result = {
        "n": len(paired), "r": float(pearson.statistic),
        "p_normal_theory": float(pearson.pvalue),
        "p_permutation": (int(extreme) + 1) / (PERMUTATIONS + 1),
        "permutations": PERMUTATIONS, "as_or_more_extreme": int(extreme),
    }
    if bootstrap:
        rng = np.random.default_rng(SEED + 2)
        estimates = []
        for _ in range(BOOTSTRAPS):
            selected = rng.integers(0, len(x), len(x))
            estimate = np.corrcoef(x[selected], y[selected])[0, 1]
            if np.isfinite(estimate):
                estimates.append(float(estimate))
        result["ci95"] = np.quantile(estimates, [0.025, 0.975]).tolist()
        result["bootstrap_draws"] = len(estimates)
    return result


def centered_ranks(values: np.ndarray) -> np.ndarray:
    ranks = pd.Series(values).rank(method="average").to_numpy()
    return ranks - ranks.mean()


def attendance_test(data: pd.DataFrame, *, column: str = "attendance_pct",
                    bootstrap: bool = False) -> dict:
    paired = data[[column, "cgpa"]].dropna()
    x, y = paired.to_numpy().T
    rank_x, rank_y = centered_ranks(x), centered_ranks(y)
    denominator = np.linalg.norm(rank_x) * np.linalg.norm(rank_y)
    if denominator == 0:
        raise ValueError("Spearman correlation requires variation in both variables.")

    observed = float(rank_x @ rank_y)
    rho = observed / denominator
    rng = np.random.default_rng(SEED)
    threshold = abs(observed) - 1e-12 * denominator
    extreme = sum(
        abs(rank_x @ rng.permutation(rank_y)) >= threshold
        for _ in range(PERMUTATIONS)
    )
    result = {
        "n": len(paired), "rho": float(rho), "p": float((int(extreme) + 1) / (PERMUTATIONS + 1)),
        "permutations": PERMUTATIONS, "as_or_more_extreme": int(extreme),
    }

    if bootstrap:
        # Resample respondent pairs and recompute ranks on each bootstrap sample.
        rng = np.random.default_rng(SEED + 1)
        estimates = []
        for _ in range(BOOTSTRAPS):
            sample = rng.integers(0, len(x), len(x))
            a, b = centered_ranks(x[sample]), centered_ranks(y[sample])
            norm = np.linalg.norm(a) * np.linalg.norm(b)
            if norm > 0:
                estimates.append(float((a @ b) / norm))
        result["ci95"] = np.quantile(estimates, [0.025, 0.975]).tolist()
        result["bootstrap_draws"] = len(estimates)
    return result


def analyze(data: pd.DataFrame, audit: dict) -> dict:
    groups = []
    for label, group in data.groupby("study_group", observed=True):
        groups.append({
            "group": label, **describe(group["cgpa"]),
            "cgpa_zero": int(group["cgpa"].eq(0).sum()),
        })
    keep = ~(data["cgpa"].eq(0) & data["completed_credits"].eq(0))
    correlations = data[VARIABLES].corr(method="spearman")
    return {
        "audit": audit,
        "alpha": ALPHA,
        "random_seed": SEED,
        "variables": {name: describe(data[name]) for name in VARIABLES},
        "study_groups": groups,
        "correlations": correlations.to_dict(),
        "mean_comparison": study_time_means(data),
        "study_time": study_time_test(data),
        "attendance_pearson": attendance_linear(data, bootstrap=True),
        "attendance": attendance_test(data, bootstrap=True),
        "sensitivity": {
            "exclude_zero_cgpa_and_credits": {
                "mean_comparison": study_time_means(data.loc[keep]),
                "study_time": study_time_test(data.loc[keep]),
                "attendance_pearson": attendance_linear(data.loc[keep]),
                "attendance": attendance_test(data.loc[keep]),
            },
            "attendance_interval_midpoint": attendance_test(
                data, column="attendance_midpoint_pct"
            ),
            "pearson_interval_midpoint": attendance_linear(
                data, column="attendance_midpoint_pct"
            ),
        },
    }


def write_results(data: pd.DataFrame, results: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    pd.DataFrame(results["variables"]).T.to_csv(output / "descriptive_statistics.csv",
                                                index_label="variable")
    pd.DataFrame(results["study_groups"]).to_csv(output / "study_groups.csv", index=False)
    pd.DataFrame(results["correlations"]).to_csv(output / "spearman_correlations.csv",
                                                index_label="variable")
    pd.DataFrame(
        results["study_time"]["dunn_holm"],
        columns=["first", "second", "z", "p_unadjusted", "p_holm"],
    ).to_csv(output / "dunn_holm.csv", index=False)
    pd.DataFrame(
        results["mean_comparison"]["shapiro_wilk"]
    ).to_csv(output / "normality_checks.csv", index=False)
    pd.DataFrame([
        {
            "scenario": name,
            "anova_n": values["mean_comparison"]["n"],
            "anova_p": values["mean_comparison"]["p"],
            "welch_anova_p": values["mean_comparison"]["welch_p"],
            "kruskal_p": values["study_time"]["p"],
            "pearson_r": values["attendance_pearson"]["r"],
            "spearman_rho": values["attendance"]["rho"],
        }
        for name, values in [
            ("primary", results),
            ("exclude_zero_cgpa_and_credits",
             results["sensitivity"]["exclude_zero_cgpa_and_credits"]),
        ]
    ]).to_csv(output / "sensitivity_comparison.csv", index=False)
    write_figures(data, results, output / "figures")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data") / DATA_NAME)
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    parser.add_argument("--download", action="store_true",
                        help="Fetch the cited workbook when the data file is absent.")
    args = parser.parse_args()
    if not args.data.is_file():
        if not args.download:
            parser.error(f"{args.data} is missing. Use --download or set --data.")
        download_workbook(args.data)

    data, audit = read_workbook(args.data)
    results = analyze(data, audit)
    write_results(data, results, args.output)
    kw, spearman = results["study_time"], results["attendance"]
    means, pearson = results["mean_comparison"], results["attendance_pearson"]
    print(f"Source: {audit['raw_rows']:,} responses, {audit['raw_columns']} columns")
    print(f"RQ1: H({kw['df']}) = {kw['h']:.4f}, p = {kw['p']:.6f}, n = {kw['n']:,}")
    print(f"RQ1 means: ANOVA F = {means['f']:.4f}, p = {means['p']:.6f}; "
          f"Welch p = {means['welch_p']:.6f}")
    print(f"RQ2 linear: Pearson r = {pearson['r']:.4f}, "
          f"permutation p = {pearson['p_permutation']:.5f}")
    print(f"RQ2: rho = {spearman['rho']:.4f}, permutation p = {spearman['p']:.5f}, "
          f"n = {spearman['n']:,}")
    print(f"Results written to {args.output.resolve()}")


if __name__ == "__main__":
    main()
