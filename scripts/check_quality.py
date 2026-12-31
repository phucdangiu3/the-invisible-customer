"""The Invisible Customer | Reproducible checks for the fixed Hillstrom snapshot.

Run python scripts/check_quality.py after notebooks 01 and 03.
Use --staged-powerbi before the Power BI commit to inspect the Git index.
No files are written. A failed check returns exit code 1.
"""
import argparse
import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import chisquare, norm

ROOT = Path(__file__).resolve().parents[1]
ARMS = ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
CONTROL, MEN, WOMEN = ARMS
SEED = 20261231
NAME = "InvisibleCustomer"
ENTRY = f"powerbi/{NAME}.pbip"
REPORT = f"powerbi/{NAME}.Report/"
MODEL = f"powerbi/{NAME}.SemanticModel/"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def close(actual, expected, label, tol=1e-6):
    if not np.allclose(actual, expected, rtol=0, atol=tol):
        raise ValueError(f"{label}: expected {expected}, got {actual}")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8-sig")


def staged_powerbi():
    """Inspect the snapshot Git would commit, including sources managed by Desktop."""
    files = set(git("ls-files", "-z", "--", "powerbi").split("\0")) - {""}
    changed = set(git("diff", "--cached", "--name-only", "-z").split("\0")) - {""}
    require(changed, "Nothing staged. Stage the PBIP and both project folders first.")
    extra = sorted(f for f in changed if f != ENTRY and not f.startswith((REPORT, MODEL)))
    require(not extra, f"Unrelated staged paths: {extra}")
    project = {f for f in files if f == ENTRY or f.startswith((REPORT, MODEL))}
    allowed = (".json", ".pbip", ".pbir", ".pbism", ".bim", ".tmdl", ".platform",
               ".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp", ".dax")
    for f in sorted(project):
        path = f.lower()
        require(path.endswith(allowed), f"Review unexpected file: {f}")
        if "/.pbi/" in path:
            require(path.endswith("/.pbi/editorsettings.json"), f"Review local metadata: {f}")

    def read(path):
        require(path in project, f"Missing from Git index: {path}")
        return json.loads(git("show", ":" + path))

    require(read(ENTRY)["artifacts"][0]["report"]["path"] == REPORT[8:-1], "Broken PBIP link")
    ref = read(REPORT + "definition.pbir")["datasetReference"]
    require(ref["byPath"]["path"] == "../" + MODEL[8:-1], "Broken semantic model link")
    read(MODEL + "definition.pbism")
    if MODEL + "model.bim" in project:
        tables = read(MODEL + "model.bim")["model"]["tables"]
        fields = {t["name"]: {m["name"] for m in t.get("measures", [])} for t in tables}
    else:
        # Desktop can convert the semantic model to TMDL on save.
        base = MODEL + "definition/"
        require({base + "model.tmdl", base + "database.tmdl"} <= project, "Missing BIM or TMDL")
        fields = {}
        for table in ("Experiment", "Budget"):
            p = base + f"tables/{table}.tmdl"
            require(p in project, f"Missing {p}")
            fields[table] = set(re.findall(r"(?m)^\s*measure\s+(.+?)\s*=", git("show", ":" + p)))
    for table, count in [("Experiment", 11), ("Budget", 7)]:
        require(len(fields.get(table, [])) >= count, f"Expected {count} measures on {table}")
    base = REPORT + "definition/"
    read(base + "version.json")
    report = read(base + "report.json")
    for package in report.get("resourcePackages", []):
        if package["type"] == "RegisteredResources":
            for item in package["items"]:
                asset = REPORT + "StaticResources/" + package["name"] + "/" + item["path"]
                require(asset in project, f"Missing asset: {asset}")
    ids = read(base + "pages/pages.json")["pageOrder"]
    pages = {"Campaign Overview": 11, "Audience Insights": 7, "Budget Decision": 6}
    require(len(ids) == len(set(ids)) == 3, "Expected three distinct report pages")
    for page_id in ids:
        folder = base + "pages/" + page_id + "/"
        title = read(folder + "page.json")["displayName"]
        visuals = [p for p in project if p.startswith(folder + "visuals/") and p.endswith("/visual.json")]
        require(title in pages and len(visuals) >= pages[title], f"Review {title}: {len(visuals)} visuals")
        del pages[title]
        for path in visuals:
            require(read(path)["name"] == path.split("/")[-2], f"Check visual ID: {path}")
        print(f"[OK] {title} | {len(visuals)} visuals")
    print(f"POWER BI PASS | {len(project)} project files | {len(changed)} staged changes")


def inputs():
    raw = pd.read_csv(ROOT / "data/raw/hillstrom.csv", dtype={"history": str, "spend": str})
    df = pd.read_csv(ROOT / "data/processed/hillstrom_clean.csv")
    require(raw.shape == (64000, 12) and df.shape == (64000, 13), "Unexpected input shape")
    require(not raw.isna().any().any() and not df.isna().any().any(), "Missing input values")
    require(df.source_row_id.is_unique and df.source_row_id.isin(range(1, 64001)).all(),
            "Missing, invalid or repeated source_row_id")
    df = df.sort_values("source_row_id").reset_index(drop=True)
    for col in ["recency", "history_cents", "spend_cents", "source_row_id"]:
        require(pd.api.types.is_integer_dtype(df[col]), f"{col} must be integer")
    flags = ["newbie", "mens", "womens", "visit", "conversion"]
    require(df[flags].isin([0, 1]).all().all(), "Invalid binary flag")
    require(df.recency.between(1, 12).all(), "Recency outside 1-12")
    require(set(df.channel) == {"Web", "Phone", "Multichannel"}, "Unexpected channel")
    require(set(df.area_type) == {"Rural", "Suburban", "Urban"}, "Unexpected area")
    require(set(df.segment) == set(ARMS), "Unexpected experimental arm")
    require((df.conversion <= df.visit).all(), "Purchase without visit")
    require(df.spend_cents.gt(0).eq(df.conversion.eq(1)).all(), "Purchase and spend disagree")

    def cents(value):
        x = Decimal(value) * 100
        require(x.is_finite() and x >= 0 and x == int(x), "Invalid currency precision or sign")
        return int(x)

    raw.insert(0, "source_row_id", np.arange(1, 64001))
    raw["zip_code"] = raw.zip_code.str.strip().replace({"Surburban": "Suburban"})
    for col in ("history", "spend"):
        raw[col] = raw[col].map(cents)
    raw = raw.rename(columns={"history": "history_cents", "spend": "spend_cents", "zip_code": "area_type"})
    pd.testing.assert_frame_equal(raw, df, check_exact=True, check_dtype=False)
    # Identical characteristics are possible. Never deduplicate randomized assignments.
    require(df.drop(columns="source_row_id").duplicated().sum() == 6562, "Repeated profile count changed")
    totals = df.groupby("segment").agg(n=("visit", "size"), visits=("visit", "sum"),
                                       buyers=("conversion", "sum"), cents=("spend_cents", "sum")).loc[ARMS]
    close(totals.values, [[21306, 2262, 122, 1390833], [21307, 3894, 267, 3031169],
                          [21387, 3238, 189, 2303811]], "Campaign summary", 0)
    print("[OK] Raw vs clean | 64,000 assignments | 9,394 visits | 578 buyers | USD 67,258.13")
    return df, totals


def experiment(df, totals):
    n, b = totals.n.to_numpy(), totals.buyers.to_numpy()
    p_srm = chisquare(n).pvalue
    cols = ["recency", "history_cents", "mens", "womens", "newbie", "channel", "history_segment", "area_type"]
    x = pd.get_dummies(df[cols], dtype=float).groupby(df.segment)
    mu, var = x.mean().loc[ARMS].to_numpy(), x.var().loc[ARMS].to_numpy()
    smd = (mu[1:] - mu[0]) / np.sqrt((var[1:] + var[0]) / 2)
    require(smd.shape == (2, 18) and np.isfinite(smd).all(), "Invalid balance matrix")
    peak = np.abs(smd).max()
    require(p_srm >= .05 and peak < .10, "Review allocation or covariate imbalance")
    print(f"[OK] Allocation p={p_srm:.4f} | 36 comparisons | max absolute SMD={peak:.4f}")

    # Two prespecified two-sided pooled tests vs the same control. Holm controls familywise error.
    rate = b / n
    lift = rate[1:] - rate[0]
    pooled = (b[1:] + b[0]) / (n[1:] + n[0])
    z = lift / np.sqrt(pooled * (1 - pooled) * (1 / n[1:] + 1 / n[0]))
    p = 2 * norm.sf(np.abs(z))
    order = np.argsort(p)
    holm = np.empty_like(p)
    holm[order] = np.minimum(1, np.maximum.accumulate(p[order] * [2, 1]))
    close(lift * 100, [.681, .311], "Conversion lift (pp)", .0005)
    np.testing.assert_allclose(holm, [3.05e-13, .000157], rtol=.005, atol=0)
    rng = np.random.default_rng(SEED)
    draws = []
    for arm in ARMS:
        values, counts = np.unique(df.loc[df.segment == arm, "spend_cents"], return_counts=True)
        size = int(counts.sum())
        freq = rng.multinomial(size, counts / size, size=20000)
        draws.append((freq @ values) / (100 * size))
    for i, arm in enumerate(ARMS[1:]):
        diff = draws[i+1] - draws[0]
        low, high = np.quantile(diff, [.025, .975])
        rpc = totals.cents / (100 * totals.n)
        point = rpc[arm] - rpc[CONTROL]
        require(low < point < high and abs(diff.mean()-point) < 6*diff.std()/np.sqrt(len(diff)),
                f"Bootstrap consistency failed: {arm}")
        print(f"[OK] {arm} vs control | {lift[i]*100:+.3f} pp | Holm p={holm[i]:.3g} | "
              f"sales lift USD {point:.4f} (95% bootstrap {low:.3f} to {high:.3f})")


def budget(df):
    """Recompute the two fixed policies from the held-out sample, using the original split."""
    budget_file = ROOT / "outputs/budget_scenarios.csv"
    data = pd.read_csv(budget_file)
    cols = ("reach_pct strategy sends extra_buyers incremental_sales_usd delivery_usd "
            "net_contribution_usd roi_pct margin_pct unit_cost_usd net_95_low_usd net_95_high_usd").split()
    require(list(data) == cols, "Budget schema changed")
    data = data.set_index(["reach_pct", "strategy"])
    require(data.index.is_unique, "Duplicate budget key: each reach and strategy must appear once")
    strategies = ["Segment ranking", "Uniform reach"]
    expected = pd.MultiIndex.from_product([[10, 20, 30, 40, 50], strategies])
    require(set(data.index) == set(expected), "Expected 5 reach caps x 2 strategies")
    require(np.isfinite(data.iloc[:, :-2].to_numpy(dtype=float)).all(), "Invalid scenario values")
    require(data.loc[data.index.get_level_values(0) != 30].iloc[:, -2:].isna().all().all(),
            "Intervals should exist only for the tested 30% scenario")
    d = df.assign(audience=df.newbie.map({0: "Existing", 1: "New"}) + " / " + df.channel)
    ids = np.random.default_rng(SEED).permutation(len(d))
    train, test = d.iloc[ids[:38400]], d.iloc[ids[38400:]]
    require(train.index.intersection(test.index).empty and len(test) == 25600, "Bad holdout split")
    sizes = d.groupby("audience").size()
    require(len(sizes) == 6, "Expected six audiences")
    # For this snapshot the training rule chooses Mens E-Mail in all six groups.
    groups = train.groupby(["audience", "segment"]).spend_cents
    prior = train.groupby("segment").spend_cents.mean()
    smoothed = (groups.sum().unstack() + 1000 * prior) / (groups.size().unstack() + 1000)
    gain = smoothed[[MEN, WOMEN]].sub(smoothed[CONTROL], axis=0) / 100
    require(prior[MEN] > prior[WOMEN] and (gain[MEN] > gain[WOMEN]).all()
            and (gain[MEN] * .40 > .05).all(), "Training policy changed")
    ranked = sizes.loc[gain[MEN].sort_values(ascending=False).index]
    hold = test.groupby(["audience", "segment"])[["conversion", "spend_cents"]].mean()
    uplift = hold.xs(MEN, level=1) - hold.xs(CONTROL, level=1)
    for reach in (10, 20, 30, 40, 50):
        n = len(d) * reach // 100
        slots = (n - ranked.cumsum() + ranked).clip(lower=0, upper=ranked)
        plans = pd.DataFrame({strategies[0]: slots, strategies[1]: sizes * (reach / 100)})
        close(plans.sum().values, [n, n], "Send counts")
        for policy, weights in plans.items():
            buyers, gross_cents = weights @ uplift
            sold, cost = gross_cents / 100, n * .05
            net = sold * .40 - cost
            row = data.loc[(reach, policy)]
            close(row.iloc[:-2].values, [n, buyers, sold, cost, net, 100*net/cost, 40, .05],
                  f"Budget at {reach}% / {policy}")
        if reach == 30:
            check_intervals(test, plans, data.loc[30].loc[strategies], n * .05)
    print("[OK] 6 audiences | 10 scenarios | sends, buyers, sales, delivery, net and ROI")


def check_intervals(test, plans, rows, cost):
    # Paired, within-stratum resampling. Both policies share the same simulated outcomes.
    rng = np.random.default_rng(SEED + 1)
    net = np.full((10000, 2), -cost)
    for (audience, arm), part in test.groupby(["audience", "segment"], sort=True):
        if arm == WOMEN:
            continue
        cents, counts = np.unique(part.spend_cents, return_counts=True)
        n = len(part)
        sample = rng.multinomial(n, counts / n, size=len(net))
        usd = (sample @ cents) / (100 * n)
        coef = plans.loc[audience].to_numpy() * (1 if arm == MEN else -1)
        net += .40 * usd[:, None] * coef
    bounds = np.quantile(net, [.025, .975], axis=0).T
    close(rows[["net_95_low_usd", "net_95_high_usd"]].values, bounds,
          "30% bootstrap limits (check NumPy version and seed)", .01)
    close(rows.net_contribution_usd.values, [-2372.87, 3332.63], "30% net USD", .005)
    lo, hi = np.quantile(net[:, 0] - net[:, 1], [.025, .975])
    print(f"[OK] 30% reach | ranked minus uniform | paired 95% interval USD [{lo:,.2f}, {hi:,.2f}]")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged-powerbi", action="store_true", help="Check only the staged Power BI project")
    args = parser.parse_args()
    if args.staged_powerbi:
        staged_powerbi()
    else:
        df, totals = inputs()
        experiment(df, totals)
        budget(df)
        print("STEP 14 PASS | 64,000 assignments | 2 Holm tests | 10 scenarios | 30% intervals")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ArithmeticError, AssertionError, TypeError, KeyError,
            subprocess.CalledProcessError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        sys.exit(1)
