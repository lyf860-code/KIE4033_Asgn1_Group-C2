# KIE4033 Assignment 1 — SDG 4

This project examines how daily study time and class attendance relate to CGPA. It uses survey responses from 1,194 computer science and engineering students at a private university in Bangladesh.

## Data

The dataset is [Students Academic Performance Evaluation Dataset, version 1](https://doi.org/10.17632/dc3797vf3t.1), published by A. T. Rahman, S. Lamia, A. H. Shishir and M. M. Barsa in 2024 under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The workbook, `Students_Performance_data_set.xlsx`, contains 31 columns and 1,194 data rows, excluding the header.

## Run with Anaconda

Tested with Python 3.14.6. Run these commands from the folder containing `analysis.py`:

```bash
conda create -n kie4033 python=3.14 -y
conda activate kie4033
python -m pip install -r requirements.txt
python analysis.py --download
```

The last command downloads the workbook if it is missing. If you already have the Excel file, place it in the project folder and run:

```bash
python analysis.py --data Students_Performance_data_set.xlsx
```

For later runs, activate the environment with `conda activate kie4033`.

## Analysis

- Compare CGPA across three study-time groups: 0–2, 3–4 and 5+ hours per day. Check normality and variance, then apply one-way ANOVA, Welch ANOVA and Kruskal–Wallis. Use Dunn–Holm comparisons after a significant rank result.
- Examine attendance and CGPA using Pearson and Spearman correlations, with 49,999 permutations and 5,000 paired bootstrap draws. The random seed is 4033.
- Keep recorded zero CGPAs in the main analysis. Repeat the tests after excluding the 35 records with both zero CGPA and zero completed credits. Check the single `94-98` attendance response separately using its midpoint, 96%.

## Output

`analysis.py` saves the summary tables and `results.json` in `outputs/`. It calls `figures.py` to produce three plots in PDF and SVG format under `outputs/figures/`.

The output tables cover descriptive statistics, study-time groups, correlations, normality checks, Dunn–Holm comparisons and the sensitivity analysis.
