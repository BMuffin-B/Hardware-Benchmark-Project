"""Hardware benchmark tracker: dashboard.

Run:  streamlit run dashboard/app.py
Reads the class MySQL database when its login is in st.secrets (.streamlit/secrets.toml, or the host's Secrets),
otherwise the local SQLite database written by the workflow (data/benchmarks.db). Also reads, read only, the per-run
Blender Open Data extracts in data/sources/.
"""
from __future__ import annotations

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy import text  # noqa: E402

from benchtrack import cloud, scoring  # noqa: E402  (same scoring code as the workflow)
from benchtrack.config import DB_PATH, load_scoring  # noqa: E402

st.set_page_config(page_title="Hardware Benchmark Tracker", page_icon="📊", layout="wide")

# Fixed colour per vendor (reference palette slots), plus a fixed marker shape, so
# colour is never the only cue and a vendor keeps its colour when filters change.
VENDOR_STYLE = {
    "NVIDIA": ("#257de0", "circle"),
    "AMD": ("#f47230", "diamond"),
    "Intel": ("#00b894", "square"),
    "Apple": ("#6a4ce2", "triangle-up"),
}
GROUP_COLOR = {"gaming": "#257de0", "productivity": "#f47230", "efficiency": "#00b894"}
GROUP_LABEL = {"gaming": "Gaming", "productivity": "Work and creative apps", "efficiency": "Power efficiency"}
STATUS_LABEL = {"current": "Current", "previous": "Previous generation", "upcoming": "Upcoming (projected)"}
ORIGIN_LABEL = {"open-data": "Real public data (Blender Open Data, CC0)", "review-approx": "Demo value approximated from public reviews", "generated": "Generated (illustrative)",
                "projected": "Projection from rumours, not a test", "mixed": "Mixed sources"}


QUERIES = {
    "components": "SELECT * FROM components ORDER BY component_id",  # fixed order: ties break the same in both databases
    "tests": "SELECT * FROM tests ORDER BY test_id",
    "results": "SELECT * FROM results ORDER BY component_id, test_id",
    "scores": "SELECT * FROM scores ORDER BY component_id",
    "runs": "SELECT * FROM runs ORDER BY published_at, run_id",
    "n_meas": "SELECT COUNT(*) AS n, MAX(test_date) AS latest, MIN(test_date) AS earliest FROM measurements",
}


def cloud_login() -> tuple | None:
    """The class database login from st.secrets (.streamlit/secrets.toml locally, Settings -> Secrets in the cloud)."""
    try:
        vals = tuple((k, str(st.secrets.get(k, ""))) for k in cloud.KEYS)
    except Exception:  # no secrets file at all
        return None
    return vals if all(v for _, v in vals) else None


@st.cache_resource
def cloud_engine(login: tuple):
    """One connection pool for the whole app, not one per rerun (the account allows 5 connections)."""
    return cloud.engine(dict(login))


@st.cache_data
def load_cloud(_engine, version: tuple):
    """All published data from the class database; `version` changes when a new run is published."""
    with _engine.connect() as con:
        return {k: pd.read_sql_query(text(sql), con) for k, sql in QUERIES.items()}


@st.cache_data
def load_local(db_mtime: float):
    with closing(sqlite3.connect(DB_PATH)) as con:
        return {k: pd.read_sql_query(sql, con) for k, sql in QUERIES.items()}


login = cloud_login()
if login:  # Stage 2 / cloud: read the class MySQL database
    eng = cloud_engine(login)
    try:
        with eng.connect() as con:
            version = tuple(con.execute(text("SELECT COUNT(*), MAX(published_at) FROM runs")).one())
    except Exception as e:
        st.title("Hardware Benchmark Tracker")
        st.error(f"Could not reach the class database ({type(e).__name__}). Check the DB_ values in the secrets.")
        st.stop()
    if not version[0]:
        st.title("Hardware Benchmark Tracker")
        st.warning("The class database has no published data yet. Run `tools/copy_to_cloud.py` or publish a run.")
        st.stop()
    d = load_cloud(eng, version)
    DATA_SOURCE = "the class MySQL database (cloud)"
else:  # Stage 1 / local: read the SQLite file written by the workflow
    if not DB_PATH.exists():
        st.title("Hardware Benchmark Tracker")
        st.warning("No data yet. Run the workflow first, for example `/refresh-dashboard data/raw/bench_2026-11-01.csv`.")
        st.stop()
    d = load_local(DB_PATH.stat().st_mtime)
    DATA_SOURCE = "the local SQLite file data/benchmarks.db"

cfg = load_scoring()
comps = d["components"].set_index("component_id")
tests = d["tests"].set_index("test_id")
results = d["results"]
latest_run = d["runs"].iloc[-1]
meas = d["n_meas"].iloc[0]

# ------------------------------------------------------------------ sidebar
st.sidebar.header("What are you shopping for?")
category = st.sidebar.radio("Part type", ["GPU", "CPU"], format_func=lambda c: {"GPU": "Graphics card (GPU)", "CPU": "Processor (CPU, incl. Mac chips)"}[c])
in_cat = comps[comps["category"] == category]
max_price = int(in_cat["msrp_usd"].max(skipna=True) or 2000)
budget = st.sidebar.slider("Your budget (US$)", 100, max_price, min(max_price, 700 if category == "GPU" else 500), step=25)
show_prev = st.sidebar.checkbox("Include previous-generation parts", True)
show_upcoming = st.sidebar.checkbox("Include upcoming parts (projections only)", False)
vendors = st.sidebar.multiselect("Brands", sorted(in_cat["vendor"].unique()), default=sorted(in_cat["vendor"].unique()))
years_all = pd.to_datetime(in_cat["release_date"]).dt.year
y_min, y_max = int(years_all.min()), int(years_all.max())
year_range = st.sidebar.slider("Release years", y_min, y_max, (y_min, y_max), key=f"years{category}") if y_min < y_max else (y_min, y_max)

st.sidebar.header("How to compare")
OVERALL = "Overall score (your weights)"
cat_tests = tests[(tests["category"] == category) & (tests["test_group"] != "input")]
cat_tests = cat_tests[cat_tests.index.isin(results["test_id"].unique())]
test_options = {OVERALL: None, **{f"{r['label']} only": tid for tid, r in cat_tests.iterrows()}}
compare_by = st.sidebar.selectbox("Compare by", list(test_options), key=f"cmp{category}",
                                  help="Pick a single test to rank every part on the same measurement, "
                                       "for example when some parts only have Blender results.")
order_by = st.sidebar.radio("Order the ranking by", ["Score, highest first", "Release date, newest first", "Release date, oldest first"])

st.sidebar.header("What matters to you?")
preset = st.sidebar.selectbox("Start from", list(cfg["presets"]))
p = cfg["presets"][preset]
w_g = st.sidebar.slider(GROUP_LABEL["gaming"], 0, 100, int(p["gaming"] * 100), key=f"g{preset}")
w_p = st.sidebar.slider(GROUP_LABEL["productivity"], 0, 100, int(p["productivity"] * 100), key=f"p{preset}")
w_e = st.sidebar.slider(GROUP_LABEL["efficiency"], 0, 100, int(p["efficiency"] * 100), key=f"e{preset}")
total = w_g + w_p + w_e or 1
weights = {"gaming": w_g / total, "productivity": w_p / total, "efficiency": w_e / total}
st.sidebar.caption(f"Weights used: gaming {weights['gaming']:.0%}, work {weights['productivity']:.0%}, "
                   f"efficiency {weights['efficiency']:.0%} (scaled to add to 100%)."
                   + ("" if compare_by == OVERALL else " Weights only apply to the overall score."))

# ------------------------------------------------------------------ score with the user's weights, or on one test
ref_id = cfg["reference_parts"][category]["component_id"]
sc = d["scores"][d["scores"]["category"] == category].copy()


def rescore(row):
    groups = {g: (None if pd.isna(row[f"{g}_score"]) else row[f"{g}_score"]) for g in scoring.GROUPS}
    return pd.Series(scoring.overall(groups, weights), index=["score", "partial_now"])


sc[["score", "partial_now"]] = sc.apply(rescore, axis=1)
# Overall score with the user's weights for every part, kept for the comparison tab whatever "Compare by" says.
overall_all = sc.set_index("component_id")[["score", "partial_now", *[f"{g}_score" for g in scoring.GROUPS]]].copy()
single_test = test_options[compare_by]
if single_test:
    idx_by_part = results[results["test_id"] == single_test].set_index("component_id")["idx"]
    sc["score"] = sc["component_id"].map(idx_by_part)
    sc["partial_now"] = False
    missing_test = sc[sc["score"].isna()]["component_id"].map(comps["name"]).tolist()
    sc = sc[sc["score"].notna()]
else:
    missing_test = []
sc = sc.join(comps.drop(columns=["category"]), on="component_id")
sc["released"] = pd.to_datetime(sc["release_date"])
sc["year"] = sc["released"].dt.year
sc["price"] = sc["component_id"].map(lambda c: scoring.price_for_value(comps.loc[c].fillna("").to_dict()))
ref_match = sc[sc["component_id"] == ref_id]
ref_row = ref_match.iloc[0] if not ref_match.empty else None
sc["value"] = sc.apply(lambda r: scoring.value_index(r["score"], r["price"], ref_row["score"] if ref_row is not None else None,
                                                     ref_row["price"] if ref_row is not None else None), axis=1)
samples = results.groupby("component_id").agg(samples=("samples", "min"), last_tested=("last_date", "max"))
sc = sc.join(samples, on="component_id")

# The "field": every released part in this category that can be ranked fairly on the current measure
# (in overall mode, only complete scores). Used for "ranks 3rd of 24" and the low / average / high range.
field = sc[sc["status"] != "upcoming"]
if not single_test:
    field = field[~field["partial_now"].astype(bool)]
field_scores = field.set_index("component_id")["score"].sort_values(ascending=False)


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def rank_in(scores: pd.Series, cid: str):
    """1-based rank of a part in a field of scores (highest first), or None if it is not in the field."""
    s = scores.sort_values(ascending=False)
    return None if cid not in s.index else int((s > s[cid]).sum()) + 1


def field_line(cid: str, scores: pd.Series, what: str) -> str:
    r = rank_in(scores, cid)
    if r is None or len(scores) < 2:
        return ""
    return (f"Ranks **{ordinal(r)} of {len(scores)}** {what} · range: low {scores.min():.0f}, "
            f"average {scores.mean():.0f}, high {scores.max():.0f}")

view = sc[sc["vendor"].isin(vendors) & sc["year"].between(*year_range)]
if not show_prev:
    view = view[view["status"] != "previous"]
if not show_upcoming:
    view = view[view["status"] != "upcoming"]
buyable = view[(view["status"] != "upcoming") & view["price"].notna() & (view["price"] <= budget)]
# In overall mode, only parts with a complete score can be picked for the headline: a partial score rests on
# fewer tests (e.g. Blender only) and would not be a fair comparison with a full one.
buyable_all = buyable
partial_in_budget = buyable[buyable["partial_now"].astype(bool)] if not single_test else buyable.iloc[0:0]
if not single_test:
    buyable = buyable[~buyable["partial_now"].astype(bool)]
score_name = "overall score" if not single_test else f"{cat_tests.loc[single_test, 'label']} index"

# ------------------------------------------------------------------ headline
noun = "graphics card" if category == "GPU" else "processor"
st.title(f"Which {noun} should you buy?")
st.caption(f"Benchmark data as of **{meas['latest']}** (tests from {meas['earliest']} to {meas['latest']}) · "
           f"last updated {latest_run['published_at'][:10]} from `{latest_run['raw_file']}` · "
           f"{int(meas['n'])} results in total from {len(d['runs'])} data batch{'es' if len(d['runs']) != 1 else ''}")

tab_best, tab_cmp, tab_how, tab_src = st.tabs(["Best value for your budget", f"Compare {noun}s head to head",
                                              "How the score is worked out", "Where the data comes from"])

# ------------------------------------------------------------------ tab: best value (headline, chart, ranking, where a part stands)
with tab_best:
    def pick_card(col, label: str, row, lines: list[str]) -> None:
        """A headline card. Unlike st.metric, long part names wrap instead of being cut off."""
        with col.container(border=True):
            st.caption(label)
            st.markdown(f"#### {row['name']}")
            for line in filter(None, lines):
                st.markdown(line)


    def headline_row(pool, measure: str, field_: pd.Series, what: str) -> None:
        best_ = pool.sort_values("value", ascending=False).iloc[0]
        fast_ = pool.sort_values("score", ascending=False).iloc[0]
        c1, c2 = st.columns(2)
        ref_name = comps.loc[ref_id, "name"]
        if best_["component_id"] == ref_id:
            vs_ref = "this is the reference part"
        elif best_["value"] >= 100:
            vs_ref = f"{best_['value'] - 100:.0f}% more {measure} per dollar than the {ref_name} (reference)"
        else:
            # Below the reference: still the best in the user's filters, so say that instead of a negative number.
            vs_ref = (f"the most {measure} per dollar among the parts in your filters "
                      f"(value {best_['value']:.0f}, where the {ref_name} reference = 100)")
        pick_card(c1, f"BEST VALUE AT ${budget:,} OR LESS", best_,
                  [f"Score **{best_['score']:.0f}** · ${best_['price']:,.0f} launch price · released {best_['year']}", vs_ref,
                   field_line(best_["component_id"], field_, what)])
        same = fast_["component_id"] == best_["component_id"]
        pick_card(c2, f"FASTEST AT ${budget:,} OR LESS", fast_,
                  [f"Score **{fast_['score']:.0f}** · ${fast_['price']:,.0f} launch price · released {fast_['year']}",
                   "the same part is also the best value" if same else f"{fast_['score'] - best_['score']:+.0f} points over the best-value pick",
                   field_line(fast_["component_id"], field_, what)])


    if buyable.empty and partial_in_budget.empty:
        st.info(f"No {noun} in the current filters costs ${budget:,} or less. Raise the budget, widen the years or include more brands.")
    elif not buyable.empty:
        best = buyable.sort_values("value", ascending=False).iloc[0]
        fastest = buyable.sort_values("score", ascending=False).iloc[0]
        if not single_test and not partial_in_budget.empty:
            st.markdown(f"**On the overall score** (parts with results in every group)")
        field_what = f"released {noun}s" + (" with a complete score" if not single_test else " with this test")
        headline_row(buyable, "performance" if not single_test else cat_tests.loc[single_test, "label"].split(" (")[0].lower(),
                     field_scores, field_what)
        st.caption(f"Score: 100 = the {comps.loc[ref_id, 'name']} (our reference part), so 150 means about 50% faster "
                   + ("overall with your chosen weights. " if not single_test else f"on {cat_tests.loc[single_test, 'label']}. ")
                   + "Value compares score per dollar with the reference part. The rank and range compare against every "
                     f"released {noun} in the database at any price, so you can see what counts as low and high.")

    # Second row: in overall mode, parts with a partial score (e.g. older cards and budget CPUs that only have Blender
    # results) cannot be picked fairly on the overall score, so compare every in-budget part on Blender instead.
    blender_tid = "gpu_blender" if category == "GPU" else "cpu_blender"
    if not single_test and not partial_in_budget.empty and blender_tid in cat_tests.index:
        bl_idx = results[results["test_id"] == blender_tid].set_index("component_id")["idx"]
        pool = buyable_all.assign(score=buyable_all["component_id"].map(bl_idx)).dropna(subset=["score"])
        ref_bl = bl_idx.get(ref_id)
        pool = pool.assign(value=[scoring.value_index(s, p, ref_bl, ref_row["price"] if ref_row is not None else None)
                                  for s, p in zip(pool["score"], pool["price"])])
        blender_row_shown = not pool.empty and pool["value"].notna().any()
        if blender_row_shown:
            n_only = len(partial_in_budget)
            st.markdown(f"**On Blender rendering only**: all {len(pool)} {noun}s at ${budget:,} or less, "
                        + ("none of which has a complete score" if n_only >= len(pool)
                           else f"including the {n_only} that only have this test"))
            bl_field = bl_idx[bl_idx.index.isin(sc[sc["status"] != "upcoming"]["component_id"])]
            headline_row(pool, "rendering speed", bl_field, f"{noun}s on Blender")
            st.caption("Blender is real public data (Blender Open Data) and the one test every part here has, so this row compares "
                       "them all on the same measurement. It says nothing about gaming.")

    else:
        blender_row_shown = False

    n_partial = int(view["partial_now"].sum())
    if not single_test and n_partial:
        if buyable.empty:
            where = ("None of the parts in your budget has a complete score, so there is no overall pick"
                     + ("; the Blender row above compares them instead." if blender_row_shown else "."))
        else:
            where = ("They are left out of the overall picks"
                     + (" and compared in the Blender row instead." if blender_row_shown else "."))
        st.info(f"**Why some parts are marked \\***: {n_partial} of the {len(view)} parts in your filters (at any price) have a "
                "*partial* score. Older and budget parts only have a Blender rendering result, and Mac chips have no gaming test, "
                "so their overall score rests on fewer tests than the others and is not a fair match for a full score. "
                f"{where} To rank everything on the same measurement, set **Compare by** to Blender rendering.")
    if missing_test:
        st.caption(f"Not shown because they have no {cat_tests.loc[single_test, 'label']} result: " + ", ".join(missing_test))
    cat_results = results[results["component_id"].isin(in_cat.index) & ~results["test_id"].str.endswith("efficiency")]
    oc = cat_results["data_origin"].value_counts()
    st.caption(f"Where these {noun} figures come from: **{oc.get('open-data', 0)} real public results** (Blender Open Data), "
               f"**{oc.get('review-approx', 0) + oc.get('generated', 0) + oc.get('mixed', 0)} demo approximations**, "
               f"{oc.get('projected', 0)} projections for unreleased parts. See 'Where the data comes from' below.")

    # ------------------------------------------------------------------ chart: score vs price or release date
    st.subheader("How much performance does each part give?")
    axis_choice = st.radio("Plot the score against", ["Launch price", "Release date"], horizontal=True, label_visibility="collapsed")
    by_date = axis_choice == "Release date"
    chart_rows = view if by_date else view[view["price"].notna()]
    highlight = {ref_id}
    if not buyable.empty:
        highlight |= {best["component_id"], fastest["component_id"]}
    label_all = len(chart_rows) <= 12
    fig = go.Figure()
    for vendor, (color, symbol) in VENDOR_STYLE.items():
        vr = chart_rows[chart_rows["vendor"] == vendor]
        if vr.empty:
            continue
        labels = [n if (label_all or c in highlight) else "" for n, c in zip(vr["name"], vr["component_id"])]
        fig.add_trace(go.Scatter(
            x=vr["released"] if by_date else vr["price"], y=vr["score"], mode="markers+text", name=vendor, text=labels,
            textposition="top center", textfont=dict(size=11),
            marker=dict(color=color, symbol=symbol, size=11, line=dict(color="white", width=2)),
            customdata=vr[["name", "value", "status", "samples", "last_tested", "price", "release_date"]].values,
            hovertemplate="<b>%{customdata[0]}</b><br>Released %{customdata[6]}<br>Launch price $%{customdata[5]:,.0f}"
                          "<br>Score %{y:.0f}<br>Value %{customdata[1]:.0f}<br>%{customdata[2]}"
                          "<br>Fewest samples per test: %{customdata[3]}<br>Last tested %{customdata[4]}<extra></extra>"))
    if not by_date:
        fig.add_vline(x=budget, line=dict(color="#666666", dash="dot", width=1.5),
                      annotation_text=f"your budget ${budget:,}", annotation_position="top right")
    fig.add_hline(y=100, line=dict(color="#b5b5b5", width=1), annotation_text=f"reference: {comps.loc[ref_id, 'name']}",
                  annotation_position="bottom right")
    fig.update_layout(height=480, margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=1.08),
                      xaxis=dict(title="Release date" if by_date else "Launch price (US$)", gridcolor="rgba(128,128,128,0.15)",
                                 tickprefix="" if by_date else "$"),
                      yaxis=dict(title=f"{score_name.capitalize()} (reference = 100)", gridcolor="rgba(128,128,128,0.15)"),
                      plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, width="stretch")
    if not label_all:
        st.caption("Labelled: the reference part, the best value and the fastest within your budget. Hover over any point for its name.")
    no_price = view[view["price"].isna()]
    if not no_price.empty and not by_date:
        st.caption("Not on the price chart (no comparable component price): " + ", ".join(
            f"{r['name']} ({r['price_basis']})" for _, r in no_price.iterrows()) + ". Switch to 'Release date' to see them.")

    # ------------------------------------------------------------------ ranking
    st.subheader("Ranking with your weights" if not single_test else f"Ranking on {cat_tests.loc[single_test, 'label']}")
    in_budget_only = st.toggle(f"Only parts at ${budget:,} or less", value=True,
                               help="Parts with no comparable price (Mac chips, upcoming parts) stay in the list, marked.")
    rank_pool = view[view["price"].isna() | (view["price"] <= budget)] if in_budget_only else view
    hidden = len(view) - len(rank_pool)
    if hidden:
        st.caption(f"{hidden} part{'s' if hidden != 1 else ''} over your budget hidden. Switch the toggle off to see every part.")
    # In overall mode, complete-score parts are ranked first and partial-score parts in a separate group below,
    # so a Blender-only score never outranks a full score it cannot fairly be compared with.
    sort_cols, sort_asc = (["score"], [False]) if order_by.startswith("Score") else \
        (["released", "score"], [order_by.endswith("oldest first"), False])
    if not single_test:
        rank = rank_pool.assign(_p=rank_pool["partial_now"].astype(bool)).sort_values(["_p", *sort_cols], ascending=[True, *sort_asc])
    else:
        rank = rank_pool.sort_values(sort_cols, ascending=sort_asc)

    bars = []  # one dict per bar row
    for _, r in rank.iterrows():
        pr, s, partial = r["price"], r["status"], bool(r["partial_now"])
        label = (f"{r['name']} ({r['year']})" + (" *" if partial else "") + (" (projected)" if s == "upcoming" else "")
                 + (" (no comparable price)" if pd.isna(pr) and s != "upcoming" else "")
                 + (" (over budget)" if pd.notna(pr) and pr > budget else ""))
        if single_test:
            parts = {"test": r["score"]}
        else:
            avail = {k: weights[k] for k in scoring.GROUPS if not pd.isna(r[f"{k}_score"]) and weights[k] > 0}
            wsum = sum(avail.values()) or 1
            parts = {g: (r[f"{g}_score"] * weights[g] / wsum if g in avail else 0) for g in scoring.GROUPS}
        bars.append({"label": label, "parts": parts, "partial": partial, "over": pd.notna(pr) and pr > budget})

    series = [("test", cat_tests.loc[single_test, "label"], GROUP_COLOR.get(cat_tests.loc[single_test, "test_group"], "#257de0"))] \
        if single_test else [(g, GROUP_LABEL[g], GROUP_COLOR[g]) for g in scoring.GROUPS]


    def tint(hex_color: str, white_share: float) -> str:
        """Mix a colour with white. Used instead of transparency, which looks darker on the dark theme."""
        h = hex_color.lstrip("#")
        rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
        return "#" + "".join(f"{round(c + (255 - c) * white_share):02x}" for c in rgb)


    def ranking_chart(rows: list[dict], pale: bool, x_max: float) -> go.Figure:
        """Stacked ranking bars. The legend uses separate plain swatches, so hatching (over budget) never shows in it."""
        fig_ = go.Figure()
        names_ = [b["label"] for b in rows]
        pattern_ = ["/" if b["over"] else "" for b in rows]               # hatched bars = over budget
        for key, label, color in series:
            fill = tint(color, 0.55) if pale else color
            fig_.add_trace(go.Bar(
                y=names_, x=[b["parts"].get(key, 0) for b in rows], name=label, orientation="h", legendgroup=key, showlegend=False,
                marker=dict(color=fill, line=dict(color="white", width=2),
                            pattern=dict(shape=pattern_, fillmode="overlay", fgcolor="rgba(0,0,0,0.55)", size=7, solidity=0.25)),
                hovertemplate="%{y}<br>" + (f"{label} adds %{{x:.1f}} points" if not single_test else "Index %{x:.0f}") + "<extra></extra>"))
            if len(series) > 1:   # legend-only swatch: a zero-length plain bar
                fig_.add_trace(go.Bar(y=[names_[0]], x=[0], name=label, orientation="h", legendgroup=key,
                                      marker=dict(color=fill), hoverinfo="skip"))
        fig_.update_layout(barmode="stack", height=110 + 26 * len(rows), margin=dict(l=10, r=10, t=60, b=10),
                           legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, xanchor="left"), yaxis=dict(autorange="reversed"),
                           xaxis=dict(title="Overall score, split into what each part of it contributes" if not single_test
                                      else f"{score_name.capitalize()} (reference = 100)", gridcolor="rgba(128,128,128,0.15)",
                                      range=[0, x_max * 1.05]),
                           plot_bgcolor="rgba(0,0,0,0)")
        return fig_


    complete_bars = [b for b in bars if not b["partial"]]
    partial_bars = [b for b in bars if b["partial"]]
    x_max = max([sum(b["parts"].values()) for b in bars] or [100])
    legend_bits = ["The year in brackets is the release year."]
    if any(b["over"] for b in bars):
        legend_bits.append("Hatched bars are over your budget.")
    if complete_bars:
        st.plotly_chart(ranking_chart(complete_bars, False, x_max), width="stretch")
        st.caption(" ".join(legend_bits))
    if partial_bars:
        st.markdown(f"**Parts with a partial score \\*** ({len(partial_bars)}): ranked separately, "
                    "not comparable with the ranking above")
        st.plotly_chart(ranking_chart(partial_bars, True, x_max), width="stretch")
        st.caption("These scores rest on fewer tests (for example Blender only, or no gaming test for Mac chips), so a longer bar "
                   "here does not mean faster than a part in the ranking above. Pale bars are a reminder of that. "
                   + ("To compare everything on the same measurement, set **Compare by** to Blender rendering. " if complete_bars else "")
                   + " ".join(legend_bits))

    table = pd.DataFrame({
        f"Rank of {len(field_scores)}": [rank_in(field_scores, c) for c in rank["component_id"]],
        "Part": rank["name"], "Brand": rank["vendor"], "Released": rank["year"], "Status": rank["status"].map(STATUS_LABEL),
        "Score": rank["score"].round(0),
        "Score type": ["single test" if single_test else ("partial *" if p_ else "complete") for p_ in rank["partial_now"]],
        "Gaming": rank["gaming_score"].round(0), "Work apps": rank["productivity_score"].round(0),
        "Efficiency": rank["efficiency_score"].round(0), "Launch price": rank["price"], "Value (ref = 100)": rank["value"].round(0),
        "Fewest samples": rank["samples"], "Last tested": rank["last_tested"],
    })
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"Launch price": st.column_config.NumberColumn(format="$%d"),
                                "Released": st.column_config.NumberColumn(format="%d"),
                                f"Rank of {len(field_scores)}": st.column_config.NumberColumn(
                                    format="%d", help=f"Position among all {len(field_scores)} released {noun}s in the database "
                                                      "that have a comparable score, at any price. Blank for partial scores and upcoming parts.")})
    thin = rank[rank["samples"] < cfg["rules"]["thin_samples"]]
    if not thin.empty:
        st.caption("⚠ Thin data (fewer than %d samples on some test): %s" % (cfg["rules"]["thin_samples"], ", ".join(thin["name"])))

    # ------------------------------------------------------------------ where a part stands against the field
    BAND = [("bottom third", "#dc3c3d"), ("middle third", "#fbb315"), ("top third", "#0aac23")]  # status colours, always with a label


    @st.cache_data
    def load_runs(key: str) -> pd.DataFrame:
        """Individual Blender Open Data runs behind the medians (read only, from the newest snapshot in data/sources)."""
        files = [Path(f) for f in key.split("|") if f]
        if not files:
            return pd.DataFrame(columns=["component_id", "run_score"])
        return pd.concat([pd.read_csv(f, usecols=["record_id", "component_id", "run_score"]) for f in files]).drop_duplicates("record_id")


    snap_dirs = sorted(p for p in (ROOT / "data" / "sources" / "blender-opendata").glob("*") if p.is_dir())
    run_files = sorted(snap_dirs[-1].glob("runs_extract*.csv")) if snap_dirs else []
    runs = load_runs("|".join(str(f) for f in run_files))

    st.subheader("Where does a part stand against the competition?")
    st.caption(f"Pick any part to see its rank among every released {noun} in the database (at any price), what counts as low, "
               "average and high, how it does in each kind of task, and how much real-world runs of it vary.")
    stand_names = list(view["name"])
    if stand_names:
        default_name = best["name"] if not buyable.empty and best["name"] in stand_names else stand_names[0]
        sel = st.selectbox("Part to look at", stand_names, index=stand_names.index(default_name), key=f"stand{category}")
        srow = view[view["name"] == sel].iloc[0]
        cid = srow["component_id"]
        # The measure to rank on: the current score, except that a partial-score part is ranked on Blender rendering,
        # the one test every released part has, since a partial overall score cannot be ranked fairly against full ones.
        stand_scores, stand_label, stand_score, stand_note = field_scores, score_name, srow["score"], ""
        if not single_test and bool(srow["partial_now"]) and srow["status"] != "upcoming":
            bl_all = results[results["test_id"] == blender_tid].set_index("component_id")["idx"]
            bl_all = bl_all[bl_all.index.isin(sc[sc["status"] != "upcoming"]["component_id"])].sort_values(ascending=False)
            if cid in bl_all.index:
                stand_scores, stand_label, stand_score = bl_all, "Blender rendering index", bl_all[cid]
                stand_note = ("Its overall score is partial \\* (fewer tests), so it is ranked here on Blender rendering, "
                              "the one test every part has.")
        c_rank, c_field = st.columns([1, 2.4])
        r = rank_in(stand_scores, cid)
        n_field = len(stand_scores)
        with c_rank:
            st.caption(f"SPEED RANK · {stand_label}")
            if r:
                st.markdown(f"<div style='font-size:2.6rem;font-weight:700;line-height:1.1'>{ordinal(r)}"
                            f"<span style='font-size:1.2rem;font-weight:400'> of {n_field}</span></div>", unsafe_allow_html=True)
                beats = int((stand_scores < stand_score).sum())
                third = BAND[min(2, int(3 * (n_field - r) / n_field))][0]
                st.markdown(f"Score **{stand_score:.0f}** · faster than **{beats} of the other {n_field - 1}** · in the **{third}**")
                if stand_note:
                    st.caption(stand_note)
            else:
                why = ("upcoming parts have projections, not test results" if srow["status"] == "upcoming"
                       else "its score is partial \\* (fewer tests) and it has no Blender result")
                st.markdown(f"**Not ranked**: {why}. Its grey-ringed dot shows where it would sit.")
        with c_field:
            if n_field < 3:
                st.caption(f"Too few released {noun}s with a comparable score to show a range.")
            else:
                fs = stand_scores
                q1, q2 = fs.quantile(1 / 3), fs.quantile(2 / 3)
                figf = go.Figure()
                y_base = -0.35
                for (band_name, color), (x0, x1) in zip(BAND, [(fs.min(), q1), (q1, q2), (q2, fs.max())]):
                    figf.add_shape(type="line", x0=x0, x1=x1, y0=y_base, y1=y_base, line=dict(color=color, width=6))
                    figf.add_annotation(x=(x0 + x1) / 2, y=y_base, text=band_name, showarrow=False, yshift=-14, font=dict(size=11))
                others = fs.drop(cid, errors="ignore")
                jitter = [((i * 37) % 7) / 12 for i in range(len(others))]     # spread the dots so close scores don't hide each other
                figf.add_trace(go.Scatter(x=others.values, y=jitter, mode="markers", name=f"other {noun}s",
                                          marker=dict(color="#9a9a9a", size=9, line=dict(color="white", width=1)),
                                          customdata=[[comps.loc[i, "name"]] for i in others.index],
                                          hovertemplate="%{customdata[0]}<br>Score %{x:.0f}<extra></extra>"))
                color, symbol = VENDOR_STYLE.get(srow["vendor"], ("#257de0", "circle"))
                ranked = r is not None
                figf.add_trace(go.Scatter(x=[stand_score], y=[0.85], mode="markers+text", name=sel, text=[sel], textposition="top center",
                                          marker=dict(color=color if ranked else "rgba(0,0,0,0)", symbol=symbol, size=17,
                                                      line=dict(color="white" if ranked else "#9a9a9a", width=2)),
                                          hovertemplate=f"{sel}<br>Score %{{x:.0f}}<extra></extra>"))
                figf.add_vline(x=fs.mean(), line=dict(color="#888888", dash="dash", width=1.5),
                               annotation_text=f"average {fs.mean():.0f}", annotation_position="top")
                figf.update_layout(height=230, margin=dict(l=10, r=10, t=40, b=10), showlegend=False, plot_bgcolor="rgba(0,0,0,0)",
                                   yaxis=dict(visible=False, range=[-0.6, 1.35]),
                                   xaxis=dict(title=f"{stand_label[0].upper() + stand_label[1:]} (reference = 100)",
                                              gridcolor="rgba(128,128,128,0.15)"))
                st.plotly_chart(figf, width="stretch")
                lo, hi = fs.idxmin(), fs.idxmax()
                st.caption(f"Range across {n_field} released {noun}s: low **{fs.min():.0f}** ({comps.loc[lo, 'name']}) · "
                           f"average **{fs.mean():.0f}** · high **{fs.max():.0f}** ({comps.loc[hi, 'name']}). "
                           "Each grey dot is one part; hover for its name.")

        # By kind of task: the three groups that make up the overall score.
        st.markdown("**By kind of task** (each scored against the reference part = 100)")
        tcols = st.columns(len(scoring.GROUPS))
        for col, g in zip(tcols, scoring.GROUPS):
            with col:
                gval = srow[f"{g}_score"]
                gfield = sc[(sc["status"] != "upcoming") & sc[f"{g}_score"].notna()].set_index("component_id")[f"{g}_score"]
                if pd.isna(gval) or gfield.empty:
                    st.markdown(f"**{GROUP_LABEL[g]}**: no test")
                    st.caption("This part has no result in this group.")
                    continue
                st.markdown(f"**{GROUP_LABEL[g]} {gval:.0f}**")
                st.progress(min(1.0, max(0.0, gval / gfield.max())))
                gr = rank_in(gfield, cid)
                st.caption(f"{'ranks ' + ordinal(gr) + ' of ' + str(len(gfield)) + ' · ' if gr else ''}average {gfield.mean():.0f} · "
                           f"high {gfield.max():.0f} ({comps.loc[gfield.idxmax(), 'name']})")
        st.caption("The bar is filled relative to the best part in that group. Older and budget parts only have a Blender result, "
                   "so their work-apps score rests on one test.")

        # Spread of real runs, where Blender Open Data has them.
        bl_row = results[(results["component_id"] == cid) & (results["test_id"] == blender_tid)]
        part_runs = runs[runs["component_id"] == cid]["run_score"]
        if not bl_row.empty and len(part_runs) >= 5 and pd.notna(bl_row["reference_value"].iloc[0]):
            ref_val = float(bl_row["reference_value"].iloc[0])
            ri = 100 * part_runs / ref_val
            p10, p50, p90 = ri.quantile(0.10), ri.median(), ri.quantile(0.90)
            st.markdown(f"**How much real runs vary**: {len(ri):,} Blender Open Data runs of the {sel}")
            figr = go.Figure(go.Histogram(x=ri.clip(ri.quantile(0.01), ri.quantile(0.99)), nbinsx=40,
                                          marker=dict(color="#9a9a9a", line=dict(color="white", width=1)),
                                          hovertemplate="Index %{x}<br>%{y} runs<extra></extra>"))
            for x, label, color in [(p10, f"poor run {p10:.0f}", BAND[0][1]), (p50, f"typical {p50:.0f}", "#888888"),
                                    (p90, f"great run {p90:.0f}", BAND[2][1])]:
                figr.add_vline(x=x, line=dict(color=color, width=2, dash="dot"), annotation_text=label, annotation_position="top")
            figr.update_layout(height=230, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="rgba(0,0,0,0)", bargap=0.05,
                               xaxis=dict(title="Blender rendering index of one run (reference = 100)", gridcolor="rgba(128,128,128,0.15)"),
                               yaxis=dict(title="Runs", gridcolor="rgba(128,128,128,0.15)"))
            st.plotly_chart(figr, width="stretch")
            st.caption(f"Poor run = slowest 10% start here ({p10:.0f}); typical = the median ({p50:.0f}), the value the score uses; "
                       f"great run = fastest 10% start here ({p90:.0f}). Runs differ because volunteers' machines have different "
                       "cooling, power limits and settings. A tall, narrow peak means the part performs consistently.")

# ------------------------------------------------------------------ tab: compare parts head to head
PICK_COLORS = ["#257de0", "#f47230", "#00b894", "#6a4ce2"]   # by pick order, so two parts of one brand still differ

with tab_cmp:
    st.markdown(f"Put up to four {noun}s against each other on every test, kind of task, price and spec. Any {noun} in the "
                "database can be picked here, whatever the sidebar filters say. Scores use the weights in the sidebar.")
    cmp_pool = in_cat.assign(_rel=pd.to_datetime(in_cat["release_date"])).sort_values("_rel", ascending=False)
    cmp_names = list(cmp_pool["name"])
    name_to_id = dict(zip(cmp_pool["name"], cmp_pool.index))
    default_ids = []
    if not buyable.empty:
        default_ids += [best["component_id"], fastest["component_id"]]
    default_ids += [ref_id]
    # Fill up to three with the next-highest complete scores in budget, so the tab opens with a real comparison.
    if not buyable.empty:
        default_ids += [c for c in buyable.sort_values("score", ascending=False)["component_id"] if c not in default_ids]
    default_ids = list(dict.fromkeys(default_ids))[:3]
    default_names = [comps.loc[i, "name"] for i in dict.fromkeys(default_ids)]
    picked = st.multiselect(f"{noun.capitalize()}s to compare (2 to 4)", cmp_names, default=default_names,
                            max_selections=4, key=f"cmp_parts{category}")
    ids = [name_to_id[n] for n in picked]
    if len(ids) < 2:
        st.info(f"Pick at least two {noun}s to compare.")
    else:
        colour = {cid_: PICK_COLORS[i] for i, cid_ in enumerate(ids)}
        swatch = lambda c: f"<span style='color:{colour[c]};font-size:1.3em'>■</span>"  # noqa: E731

        # Overall score, rank and value for each picked part (with the sidebar weights).
        ov = overall_all.reindex(ids)
        ref_ov = overall_all.loc[ref_id, "score"] if ref_id in overall_all.index else None
        ref_price = scoring.price_for_value(comps.loc[ref_id].fillna("").to_dict())
        ov_field = overall_all[~overall_all["partial_now"].astype(bool)]
        ov_field = ov_field[ov_field.index.isin(comps[comps["status"] != "upcoming"].index)]["score"]
        info = {}
        for cid_ in ids:
            c = comps.loc[cid_]
            price = scoring.price_for_value(c.fillna("").to_dict())
            score = ov.loc[cid_, "score"] if cid_ in overall_all.index else None
            partial = bool(ov.loc[cid_, "partial_now"]) if cid_ in overall_all.index else False
            value = scoring.value_index(score, price, ref_ov, ref_price) if score is not None and pd.notna(score) else None
            info[cid_] = {"price": price, "score": score, "partial": partial, "value": value,
                          "rank": None if partial or c["status"] == "upcoming" else rank_in(ov_field, cid_)}

        # Who wins what among the picked parts (only parts that can be compared fairly on that measure).
        def winner(vals: dict) -> str | None:
            vals = {k: v for k, v in vals.items() if v is not None and pd.notna(v)}
            return max(vals, key=vals.get) if len(vals) >= 2 else None

        complete_ids = [i for i in ids if not info[i]["partial"] and comps.loc[i, "status"] != "upcoming"]
        badges = {i: [] for i in ids}
        for label, vals in [("Fastest overall", {i: info[i]["score"] for i in complete_ids}),
                            ("Best value", {i: info[i]["value"] for i in complete_ids}),
                            *[(f"Best at {GROUP_LABEL[g].lower()}", {i: ov.loc[i, f"{g}_score"] for i in complete_ids})
                              for g in scoring.GROUPS]]:
            w = winner(vals)
            if w:
                badges[w].append(label)

        st.markdown("#### At a glance")
        cols = st.columns(len(ids))
        for col, cid_ in zip(cols, ids):
            c, i_ = comps.loc[cid_], info[cid_]
            with col.container(border=True):
                st.markdown(f"{swatch(cid_)} **{c['name']}**", unsafe_allow_html=True)
                st.caption(f"{c['vendor']} · released {str(c['release_date'])[:4]} · {STATUS_LABEL.get(c['status'], c['status'])}")
                if i_["score"] is not None and pd.notna(i_["score"]):
                    st.markdown(f"Overall score **{i_['score']:.0f}**" + (" \\* *(partial)*" if i_["partial"] else ""))
                else:
                    st.markdown("Overall score: no data")
                if i_["rank"]:
                    st.markdown(f"Ranks **{ordinal(i_['rank'])} of {len(ov_field)}** released {noun}s")
                st.markdown(f"Launch price **${i_['price']:,.0f}**" if pd.notna(i_["price"]) else f"Launch price: {c['price_basis']}")
                if i_["value"] is not None and pd.notna(i_["value"]):
                    st.markdown(f"Value **{i_['value']:.0f}** (reference = 100)")
                for b in badges[cid_]:
                    st.markdown(f":green-badge[{b}]")
        notes = []
        if any(info[i]["partial"] for i in ids):
            notes.append("Parts marked \\* have a partial overall score (fewer tests), so they do not get the green "
                         "'best at' badges here. Compare them on the individual tests below instead.")
        if any(comps.loc[i, "status"] == "upcoming" for i in ids):
            notes.append("Upcoming parts have projections from rumours, not test results, and never win a badge.")
        if notes:
            st.info(" ".join(notes))

        # Head to head on each test, as an index against the reference part (bars of the same length = same speed).
        st.markdown("#### Head to head on each test")
        r_ = results[results["component_id"].isin(ids) & (results["test_group"] != "input")].merge(
            tests[["label", "unit"]], left_on="test_id", right_index=True)
        test_order = [t for t in cat_tests.index if t in set(r_["test_id"])]
        figc = go.Figure()
        for cid_ in ids:
            rr = r_[r_["component_id"] == cid_].set_index("test_id").reindex(test_order)
            figc.add_trace(go.Bar(
                y=[tests.loc[t, "label"] for t in test_order], x=rr["idx"], name=comps.loc[cid_, "name"], orientation="h",
                marker=dict(color=colour[cid_], line=dict(color="white", width=1)),
                customdata=list(zip(rr["value"].round(1), rr["unit"].fillna(""), rr["data_origin"].map(ORIGIN_LABEL).fillna(""))),
                hovertemplate=f"<b>{comps.loc[cid_, 'name']}</b><br>%{{y}}<br>Index %{{x:.0f}}<br>Result %{{customdata[0]}} %{{customdata[1]}}"
                              "<br>%{customdata[2]}<extra></extra>"))
        figc.add_vline(x=100, line=dict(color="#888888", dash="dash", width=1.5),
                       annotation_text="reference = 100", annotation_position="bottom right")
        figc.update_layout(barmode="group", height=120 + 26 * len(test_order) * len(ids), margin=dict(l=10, r=10, t=60, b=10),
                           legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, xanchor="left", traceorder="normal"),
                           yaxis=dict(autorange="reversed"), plot_bgcolor="rgba(0,0,0,0)",
                           xaxis=dict(title="Index (reference part = 100, higher is better)", gridcolor="rgba(128,128,128,0.15)"))
        st.plotly_chart(figc, width="stretch")
        missing = [f"{comps.loc[i, 'name']}: " + ", ".join(tests.loc[t, "label"] for t in test_order
                                                           if t not in set(r_[r_["component_id"] == i]["test_id"]))
                   for i in ids if set(test_order) - set(r_[r_["component_id"] == i]["test_id"])]
        st.caption("A missing bar means no result for that test. " + ("No result for " + "; ".join(missing) + ". " if missing else "")
                   + "Indices above 200 are capped at 200 in the score.")

        # How much faster: each part against a chosen baseline.
        st.markdown("#### How much faster or slower?")
        base_name = st.selectbox("Compare against", picked, key=f"cmp_base{category}")
        base = name_to_id[base_name]
        rows = {}
        for t in test_order:
            b_val = r_[(r_["component_id"] == base) & (r_["test_id"] == t)]["value"]
            row_ = {}
            for cid_ in ids:
                v = r_[(r_["component_id"] == cid_) & (r_["test_id"] == t)]["value"]
                if cid_ == base:
                    row_[comps.loc[cid_, "name"]] = "baseline" if not v.empty else "no data"
                elif v.empty or b_val.empty:
                    row_[comps.loc[cid_, "name"]] = "no data"
                else:
                    row_[comps.loc[cid_, "name"]] = f"{100 * (v.iloc[0] / b_val.iloc[0] - 1):+.0f}%"
            rows[tests.loc[t, "label"]] = row_
        for label, key in [("Overall score", "score"), ("Value (score per dollar)", "value")]:
            row_ = {}
            for cid_ in ids:
                bv, v = info[base][key], info[cid_][key]
                ok = all(x is not None and pd.notna(x) for x in (bv, v)) and not info[base]["partial"] and not info[cid_]["partial"]
                row_[comps.loc[cid_, "name"]] = ("baseline" if cid_ == base else f"{100 * (v / bv - 1):+.0f}%") if ok else "not comparable"
            rows[label] = row_
        row_ = {}
        for cid_ in ids:
            bp, p_ = info[base]["price"], info[cid_]["price"]
            if pd.isna(p_):
                row_[comps.loc[cid_, "name"]] = "no comparable price"
            elif cid_ == base:
                row_[comps.loc[cid_, "name"]] = f"${p_:,.0f} (baseline)"
            else:
                row_[comps.loc[cid_, "name"]] = f"${p_:,.0f}" + (f" ({'+' if p_ >= bp else '-'}${abs(p_ - bp):,.0f})" if pd.notna(bp) else "")
        rows["Launch price"] = row_
        def tone(v: str) -> str:   # the sign stays in the text, so colour is never the only cue
            if v.startswith("+") and v != "+0%":
                return "color: #53c556"
            return "color: #e66767" if v.startswith("-") else ""

        diff_df = pd.DataFrame(rows).T
        st.dataframe(diff_df.style.map(tone, subset=[c for c in diff_df.columns if c != base_name]), width="stretch")
        st.caption(f"+25% means 25% faster (or more) than the {base_name} on that row; −25% means 25% slower. "
                   "'Not comparable' means one of the two has a partial overall score.")

        # Consistency: spread of real Blender runs, where Blender Open Data has them.
        box_ids = [i for i in ids if (runs["component_id"] == i).sum() >= 5]
        ref_bl_val = results[(results["test_id"] == blender_tid)]["reference_value"].dropna()
        if box_ids and not ref_bl_val.empty:
            st.markdown("#### How consistent are real runs? (Blender Open Data)")
            figb = go.Figure()
            for cid_ in box_ids:
                ri = 100 * runs[runs["component_id"] == cid_]["run_score"] / float(ref_bl_val.iloc[0])
                ri = ri.clip(ri.quantile(0.01), ri.quantile(0.99))
                figb.add_trace(go.Box(x=ri, name=f"{comps.loc[cid_, 'name']} ({(runs['component_id'] == cid_).sum():,} runs)",
                                      marker=dict(color=colour[cid_]), boxpoints=False, orientation="h"))
            figb.update_layout(height=100 + 55 * len(box_ids), margin=dict(l=10, r=10, t=20, b=10), showlegend=False,
                               plot_bgcolor="rgba(0,0,0,0)", yaxis=dict(autorange="reversed"),
                               xaxis=dict(title="Blender rendering index of one run (reference = 100)", gridcolor="rgba(128,128,128,0.15)"))
            st.plotly_chart(figb, width="stretch")
            st.caption("The box holds the middle half of runs, the line inside it is the median (the value the score uses), and the "
                       "whiskers show the usual spread. A narrow box means the part performs consistently from machine to machine.")

        # Specs side by side, with the key differences spelled out.
        st.markdown("#### Specifications")
        spec_rows = {"Brand": "vendor", "Family": "family", "Status": "status", "Released": "release_date",
                     "Launch price (US$)": "msrp_usd", "Price basis": "price_basis", "Cores / shaders": "cores",
                     "Threads": "threads", "Boost clock (GHz)": "boost_clock_ghz", "Memory (GB)": "memory_gb",
                     "Memory type": "memory_type", "Rated power (W)": "power_w", "Process": "process_node",
                     "Spec confidence": "spec_confidence"}
        diffs = []
        for label, col_, unit, better in [("cores / shaders", "cores", "", "more"), ("memory", "memory_gb", " GB", "more"),
                                          ("rated power", "power_w", " W", "less")]:
            vals = pd.to_numeric(comps.loc[ids, col_], errors="coerce").dropna()
            if len(vals) >= 2 and vals.max() != vals.min():
                hi_, lo_ = vals.idxmax(), vals.idxmin()
                diffs.append(f"**{label.capitalize()}**: {comps.loc[hi_, 'name']} {vals.max():,.0f}{unit} vs "
                             f"{comps.loc[lo_, 'name']} {vals.min():,.0f}{unit}"
                             + (" (higher draw means more heat and a bigger power supply)" if col_ == "power_w" else ""))
        if diffs:
            st.markdown("\n".join(f"- {x}" for x in diffs))
        st.dataframe(pd.DataFrame({comps.loc[i, "name"]: [comps.loc[i, c] for c in spec_rows.values()] for i in ids},
                                  index=list(spec_rows)).astype(str).replace({"nan": "–", "None": "–"}), width="stretch")
        st.caption("Specs: manufacturer pages for current parts, published spec lists for older ones, reports for upcoming parts. "
                   "More cores or memory does not always mean faster (NVIDIA, AMD and Intel count cores and shaders differently); "
                   "the tests above are the better guide.")
        with st.expander("All benchmark results (result, then index against the reference part in brackets)"):
            r_["cell"] = r_.apply(lambda x: f"{x['value']:,.1f} {x['unit']}" + (f"  ({x['idx']:.0f})" if pd.notna(x["idx"]) else ""), axis=1)
            piv = r_.pivot_table(index="label", columns="component_id", values="cell", aggfunc="first").reindex(columns=ids)
            piv.columns = [comps.loc[i, "name"] for i in ids]
            st.dataframe(piv.fillna("no data"), width="stretch")
with tab_how:
    st.markdown(f"""
**Reference part:** every test is scored against the **{comps.loc[ref_id, 'name']}** = 100.
*Why:* {cfg['reference_parts'][category]['why']}

**Steps**
1. For each part and test, the result is the average of all accepted results, weighted by how many samples each had.
2. Each result becomes an index: 100 × part's result ÷ reference part's result. An index is capped at {cfg['rules']['index_cap']}.
3. Group score = average of the part's indices in that group (gaming, work apps, efficiency).
4. Overall score = your weights × group scores. {cfg['rules']['missing_group']}
5. {cfg['rules']['value_index']}

**Default weights and why**
""")
    for g in scoring.GROUPS:
        st.markdown(f"- **{GROUP_LABEL[g]} {cfg['default_weights'][g]:.0%}**: {cfg['weight_rationale'][g]}")
    st.markdown(f"**Why the cap:** {cfg['rules']['index_cap_why']}")
    st.markdown("**Breakdown for one part**")
    pick = st.selectbox("Part", list(view["name"]), key="breakdown")
    pid = view[view["name"] == pick]["component_id"].iloc[0]
    br = results[results["component_id"] == pid].merge(tests[["label", "unit"]], left_on="test_id", right_index=True)
    br = br[br["test_group"] != "input"]
    st.dataframe(pd.DataFrame({
        "Test": br["label"], "Counts towards": br["test_group"].map(GROUP_LABEL), "Result": br["value"].round(1),
        "Reference result": br["reference_value"].round(1), "Index": br["idx"].round(1),
        "Index before cap": br["idx_uncapped"].round(1), "Samples": br["samples"], "Last tested": br["last_date"],
        "Data type": br["data_origin"].map(ORIGIN_LABEL),
        "Lower-priority results set aside": br["set_aside"]}), hide_index=True, width="stretch")
    row = view[view["component_id"] == pid].iloc[0]
    parts = [f"{weights[g]:.2f} × {row[f'{g}_score']:.1f} ({GROUP_LABEL[g].lower()})" for g in scoring.GROUPS
             if not pd.isna(row[f"{g}_score"]) and weights[g] > 0]
    wsum = sum(weights[g] for g in scoring.GROUPS if not pd.isna(row[f"{g}_score"]) and weights[g] > 0)
    st.code(f"overall = ({' + '.join(parts)}) ÷ {wsum:.2f} = {row['score']:.1f}", language=None)

with tab_src:
    st.markdown("""
- **Specifications** come from each manufacturer's product page for current parts, and from Wikipedia's published spec lists (launch dates and prices) for older GeForce cards and budget CPUs; links per part below. Upcoming parts use press reports and leaks and are marked *rumored*.
- **Blender rendering results (GPU and CPU) are real public data** from [Blender Open Data](https://opendata.blender.org/) (CC0 licence):
  the median of single-device runs on Blender 4.5, recomputable from `data/sources/blender-opendata/`. Anyone can submit runs,
  so settings (cooling, power limits, overclocks) vary.
- **All other benchmark results are DEMO values** for this class project: rounded approximations of figures that are easy to find in
  public reviews and 3DMark/Geekbench listings. They were not measured by us and are not copied from any one site.
- Where real open data exists for a part and test, demo values for that test are set aside and do not count.
- **Upcoming parts** have *projections* only, built from rumoured specs. They are hidden unless you switch them on, and never shown as best value.
- Every number traces back to a line in a raw file in `data/raw/`; the run logs in `work/runs/` record each step.
""")
    st.dataframe(pd.DataFrame({"Part": view["name"], "Spec source": view["spec_source"], "Spec confidence": view["spec_confidence"]}),
                 hide_index=True, width="stretch", column_config={"Spec source": st.column_config.LinkColumn()})
    st.markdown("**Data batches loaded**")
    st.caption(f"Read from {DATA_SOURCE}. Each batch was checked by a reviewer and approved by a team member before publishing.")
    st.dataframe(d["runs"][["run_id", "raw_file", "published_at", "rows_accepted", "rows_rejected", "reviewer_verdict", "approved_by"]]
                 .rename(columns={"run_id": "Run", "raw_file": "File", "published_at": "Published", "rows_accepted": "Rows used",
                                  "rows_rejected": "Rows rejected", "reviewer_verdict": "Reviewer", "approved_by": "Approved by"}),
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ limits
st.divider()
st.markdown(
    "**What this data cannot tell you:** apart from the Blender rendering results, the benchmark figures are demo approximations, "
    "not our own tests, so treat rankings as illustrative. Blender results come from volunteers' machines with unknown settings. Prices are launch prices, not today's street prices. Scores do not cover upscaling or frame generation, "
    "driver stability, noise, or how a part performs in *your* specific games or apps. Mac chips are compared on CPU tests "
    "only and are sold only inside whole computers, so their value cannot be compared fairly. Upcoming parts are guesses.")
