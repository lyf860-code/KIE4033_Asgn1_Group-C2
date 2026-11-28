# KIE4033 Assignment 1 · SDG 4 Quality Education

This project examines daily study time and class attendance in relation to current CGPA. The survey covers 1,194 students from the computer science and engineering department of a private university in Bangladesh.

## Data source

Rahman, A. T., Lamia, S., Shishir, A. H., & Barsa, M. M. (2024). *Students Academic Performance Evaluation Dataset* (Version 1) [Data set]. Mendeley Data. [https://doi.org/10.17632/dc3797vf3t.1](https://doi.org/10.17632/dc3797vf3t.1). The publisher lists the data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The workbook is `Students_Performance_data_set.xlsx`. The worksheet has 1,195 rows including the header. The `--download` option retrieves the workbook from the publisher and verifies the SHA-256 of the cited file. You can also use a local copy from the dataset page.

## Run the analysis

The project was tested with Anaconda Python 3.14.6. The pinned dependencies support Python 3.12 or newer. Run these commands from the project folder.

```bash
conda create -n kie4033 python=3.14 -y
conda activate kie4033
python -m pip install -r requirements.txt
python analysis.py --download
```

For later runs, activate the existing environment with `conda activate kie4033`.

For an existing download, pass the Excel path explicitly.

```bash
python analysis.py --data "/path/to/Students_Performance_data_set.xlsx"
```

The script writes descriptive statistics, study-group summaries, correlations, normality checks, Dunn–Holm comparisons, a sensitivity table and `results.json` to `outputs/`. The `outputs/figures/` directory contains three vector figures in PDF and SVG. Use `--output` to choose a different directory.

## Analysis decisions

- **Study time and CGPA.** Group the original whole-hour responses as 0–2, 3–4, and 5+ hours per day. Check group normality with Shapiro–Wilk and variances with median-centred Levene. Compare means with one-way and Welch ANOVA. Compare the ranked distributions with Kruskal–Wallis. Following a significant rank result, use Dunn comparisons with Holm-adjusted p-values.
- **Attendance and CGPA.** Estimate Pearson correlation on the original values and Spearman correlation on average ranks. Each two-sided p-value uses 49,999 shuffled pairings and the plus-one calculation. Each 95% interval uses 5,000 paired bootstrap draws. Random seeds are fixed.
- **Sensitivity.** The primary attendance analysis uses 1,193 valid numeric pairs. The workbook records one attendance response as `94-98`. A sensitivity run substitutes 96%. A separate run excludes the 35 responses with both zero CGPA and zero completed credits. The other zero CGPA observations remain as recorded.

## Reproduction check

| Output | Expected value |
|---|---:|
| Worksheet responses | 1,194 |
| One-way ANOVA F | 1.2313 |
| One-way ANOVA p-value | 0.292279 |
| Welch ANOVA p-value | 0.316079 |
| Kruskal–Wallis H (df = 2) | 9.6032 |
| Kruskal–Wallis p-value | 0.008217 |
| Pearson r | 0.0648 |
| Pearson two-sided permutation p-value | 0.02526 |
| Spearman rho | 0.2034 |
| Two-sided permutation p-value | 0.00002 |

The mean comparison is sensitive to excluding the 35 responses with both zero CGPA and zero completed credits. In that sample, ordinary ANOVA gives p = 0.0425 and Welch ANOVA gives p = 0.0618. These results belong alongside the rank comparison in the discussion.

## Files for GitHub

Upload the contents of this folder to the repository root. `analysis.py` runs the analysis and `figures.py` generates the figures. The dependency versions are recorded in `requirements.txt`. The original Excel workbook is available from its publisher, and generated outputs can be reproduced with the commands above.

To upload through the GitHub website:

1. Extract the ZIP archive on your computer.
2. Create a repository, for example `KIE4033-SDG4-Bangladesh`. Choose Public if the lecturer should be able to access it without an invitation. Leave Add README off because this project already includes one.
3. On an empty repository page, select **uploading an existing file**. For an existing repository, select **Add file > Upload files**.
4. Upload `analysis.py`, `figures.py`, `requirements.txt` and `README.md` together, so they appear at the repository root. Upload the extracted files rather than the ZIP archive.
5. Enter a commit message such as `Add SDG4 Bangladesh analysis` and submit the commit.
6. Check that the files and README appear on the repository home page.

After GitHub assigns the repository URL, enter it in the report's **Code availability** section.
