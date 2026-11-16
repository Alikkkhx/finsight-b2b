"""Read-only consistency checks for documentation and requirements oracles.

Not application tests. Run from any directory with Python's standard library.
"""

import json
import re
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
errors = []
counts = {"structure": 0, "links": 0, "oracles": 0}


def check(condition, label, category="structure"):
    counts[category] += 1
    if not condition:
        errors.append(label)


def equal(actual, expected, label):
    check(actual == expected, f"{label}: {actual!r} != {expected!r}", "oracles")


def prose(text):
    return re.sub(r"(?ms)^```[^\n]*\n.*?^```\s*$", "", text)


markdown = [ROOT / name for name in ("README.md", "AGENTS.md", "CHANGELOG.md")]
markdown += sorted((ROOT / "docs").rglob("*.md"))
markdown += [
    ROOT / path / "README.md"
    for path in ("apps/web", "apps/api", "packages/contracts", "data/synthetic", "infra/docker")
]
texts = {p: p.read_text(encoding="utf-8") for p in markdown}
for path, text in texts.items():
    label = str(path.relative_to(ROOT))
    check("\ufffd" not in text and not text.startswith("\ufeff"), f"Encoding: {label}")
    check(len(re.findall(r"(?m)^```", text)) % 2 == 0, f"Unclosed fence: {label}")
    check(not re.search(r"[ \t]+$", text, re.M), f"Trailing whitespace: {label}")
    for target in re.findall(r"\[[^\]\n]+\]\(([^\n)]+)\)", prose(text)):
        url = urlsplit(target)
        if url.scheme in ("https", "http", "mailto"):
            continue
        check(not url.scheme, f"Unexpected link scheme: {label}: {target}", "links")
        dest = (path.parent / unquote(url.path)).resolve() if url.path else path
        check(
            dest.is_relative_to(ROOT) and dest.is_file(),
            f"Broken file link: {label}: {target}",
            "links",
        )
        if url.fragment and dest.is_file():
            anchor = unquote(url.fragment)
            content = dest.read_text(encoding="utf-8")
            check(f'id="{anchor}"' in content, f"Broken anchor: {label}: {target}", "links")

spec = texts[ROOT / "docs/TECHNICAL_SPEC.md"]
readme = texts[ROOT / "README.md"]
agents = texts[ROOT / "AGENTS.md"]
requirements = texts[ROOT / "docs/requirements.md"]
check(
    re.findall(r'(?m)^<a id="section-(\d+)"></a>$', spec) == [str(i) for i in range(1, 26)],
    "Spec anchors 1..25",
)
check(
    re.findall(r"(?m)^\*\*(\d+)\. ", spec) == [str(i) for i in range(1, 26)], "Spec sections 1..25"
)
check("Technical Specification v1.2" in spec, "Spec version")
check("ТЗ v1.2" in readme, "README specification version")
for key in ("customer_evidence:read", "customer_detail", "SeaweedFS", "DPD30+"):
    check(key in spec and key in readme, f"README/spec shared decision: {key}")
check("один небольшой шаг" in agents, "AGENTS step granularity")
check("не разрешает следующий" in agents, "AGENTS stop boundary")
check("одна явно начатая фаза" not in spec, "Old phase-at-once instruction remains")
check("В репозитории пока опубликован только README" not in readme, "Stale README status")
check("Сохранённый документ v1.1 ещё не содержит" not in readme, "Unmerged README note")
ids = re.findall(r"(?m)^\| (FS-\d{3}) \|", requirements)
check(ids == [f"FS-{i:03d}" for i in range(1, 31)], "Traceability IDs 001..030")
pilot_ids = re.findall(r"(?m)^\| (BP-\d{3}) \|", requirements)
check(pilot_ids == [f"BP-{i:03d}" for i in range(1, 10)], "Bank pilot IDs 001..009")
check(all(f"**{item} —" in spec for item in pilot_ids), "Bank pilot requirements appear in spec")
adr_files = sorted((ROOT / "docs/decisions").glob("[0-9]*.md"))
adr_registry = texts[ROOT / "docs/decisions/README.md"]
registered = sorted(re.findall(r"\]\((\d{4}-[^)]+\.md)\)", adr_registry))
check(registered == [p.name for p in adr_files], "ADR registry matches documents")
check(
    [p.name[:4] for p in adr_files] == [f"{i:04d}" for i in range(1, len(adr_files) + 1)],
    "Consecutive ADR identifiers",
)
for path in adr_files:
    text = texts[path]
    for phrase in ("Статус:", "Контекст:", "Решение:", "Альтернативы:", "Последствия:", "Проверки"):
        check(phrase in text, f"ADR structure {path.name}: {phrase}")

data = json.loads((ROOT / "docs/validation/expected_acceptance.json").read_text(encoding="utf-8"))
check(data["spec_version"] == "1.2", "Oracle version")
s = data["sales"]
n0, n1 = D(s["plan_funded_applications"]), D(s["actual_funded_applications"])
a0, a1 = D(s["plan_mean_amount"]), D(s["actual_mean_amount"])
v0, v1 = n0 * a0, n1 * a1
equal(v0, D(s["plan_volume"]), "Sales plan")
equal(v1, D(s["actual_volume"]), "Sales actual")
equal(v1 / v0 * 100, D(s["achievement_percent"]), "Achievement")
equal(v1 - v0, D(s["variance_amount"]), "Variance")
equal((v1 - v0) / v0 * 100, D(s["variance_percent"]), "Variance percent")
cn = (n1 - n0) * (a0 + a1) / 2
ca = (a1 - a0) * (n0 + n1) / 2
equal(cn, D(s["shapley_count_contribution"]), "Count Shapley")
equal(ca, D(s["shapley_mean_amount_contribution"]), "Amount Shapley")
equal(v1 - v0 - cn - ca, D(s["shapley_residual"]), "Shapley residual")
for product in s["products"]:
    equal(
        D(product["actual_funded_applications"]) * D(product["actual_mean_amount"]),
        D(product["actual_volume"]),
        "Product actual",
    )
    equal(
        D(product["actual_volume"]) - D(product["plan_volume"]),
        D(product["variance_amount"]),
        "Product variance",
    )
equal(sum(D(p["plan_volume"]) for p in s["products"]), v0, "Segment plan total")
equal(sum(D(p["actual_volume"]) for p in s["products"]), v1, "Segment actual total")
equal(sum(D(p["variance_amount"]) for p in s["products"]), v1 - v0, "Segment variance total")
equal(sum(p["actual_funded_applications"] for p in s["products"]), int(n1), "Segment funded count")

risk = data["risk_boundary_fixture"]
loans = risk["loans"]
balance = sum(D(x["outstanding_balance"]) for x in loans)
equal(balance, D(risk["total_outstanding"]), "Risk total")
for threshold in (30, 90):
    selected = [x for x in loans if x["days_past_due"] >= threshold]
    value = sum(D(x["outstanding_balance"]) for x in selected)
    equal(value, D(risk[f"dpd{threshold}_outstanding"]), f"DPD{threshold} balance")
    equal(
        value / balance * 100,
        D(risk[f"dpd{threshold}_balance_percent"]),
        f"DPD{threshold} balance rate",
    )
    equal(
        D(len(selected)) / len(loans) * 100,
        D(risk[f"dpd{threshold}_count_percent"]),
        f"DPD{threshold} count rate",
    )

c = data["customer_transitions"]
check(date.fromisoformat(c["date_start"]) < date.fromisoformat(c["date_end"]), "Customer dates")
groups = c["groups"]
check(len({g["name"] for g in groups}) == len(groups), "Unique oracle groups")
for endpoint in ("start", "end"):
    active = sum(g["count"] for g in groups if g[endpoint] != "outside")
    problematic = sum(g["count"] for g in groups if g[endpoint] == "problematic")
    equal(active, c[f"active_{endpoint}"], f"Customer {endpoint} population")
    equal(problematic, c[f"problematic_{endpoint}"], f"Customer {endpoint} problematic")
    equal(
        D(problematic) / active * 100, D(c[f"rate_{endpoint}_percent"]), f"Customer {endpoint} rate"
    )
equal(c["first_observed"] + c["recurrent"], c["onsets"], "Onset classification")
equal(
    c["problematic_start"]
    + c["onsets"]
    + c["problematic_entrants"]
    - c["recoveries_in_common_portfolio"]
    - c["problematic_exits"],
    c["problematic_end"],
    "Customer transition bridge",
)
equal(c["active_start"] + c["all_entrants"] - c["all_exits"], c["active_end"], "Active bridge")
equal(
    D(c["rate_end_percent"]) - D(c["rate_start_percent"]),
    D(c["rate_change_percentage_points"]),
    "Percentage points",
)
equal(
    D(c["problematic_end"] - c["problematic_start"]) / c["problematic_start"] * 100,
    D(c["count_growth_percent"]),
    "Count growth",
)
equal(
    sum(g["count"] for g in groups if g["start"] == "outside"), c["all_entrants"], "Group entrants"
)
equal(sum(g["count"] for g in groups if g["end"] == "outside"), c["all_exits"], "Group exits")
equal(
    sum(g["count"] for g in groups if g["start"] == "healthy" and g["end"] == "problematic"),
    c["onsets"],
    "Group onsets",
)
equal(
    sum(g["count"] for g in groups if g["start"] == "problematic" and g["end"] == "healthy"),
    c["recoveries_in_common_portfolio"],
    "Group recoveries",
)

scope = data["scope_fixture"]
for key in ("branch_17", "all_branches"):
    selected = [x for x in scope["loans"] if key == "all_branches" or x["branch"] == "17"]
    customers = {x["customer"] for x in selected}
    problematic = {x["customer"] for x in selected if x["dpd"] >= 30}
    equal(len(customers), scope[key]["active_customers"], f"Scope {key} distinct")
    equal(len(problematic), scope[key]["problematic_customers"], f"Scope {key} problematic")
    if key == "branch_17":
        equal(
            sum(x["dpd"] >= 30 for x in selected),
            scope[key]["delinquent_loans"],
            "Loan count differs from customer count",
        )
        equal(
            {cid: max(x["dpd"] for x in selected if x["customer"] == cid) for cid in customers},
            scope[key]["max_dpd"],
            "Hidden loan cannot affect allowed customer state",
        )

p = data["payment_fixture"]
for target, suffix in ((p["due_date"], "due"), (p["as_of"], "as_of")):
    paid = sum(
        D(x["allocated"])
        for x in p["payments"]
        if date.fromisoformat(x["date"]) <= date.fromisoformat(target)
    )
    equal(paid, D(p[f"paid_at_{suffix}"]), f"Payment allocated at {suffix}")
    equal(
        D(p["principal_due"]) - paid,
        D(p[f"remaining_at_{suffix}"]),
        f"Payment remaining at {suffix}",
    )
equal(
    sum(D(x["amount"]) - D(x["allocated"]) for x in p["payments"]),
    D(p["unallocated"]),
    "Payment unallocated",
)
check(p["source_dpd_is_not_recomputed"] is True, "Source DPD policy")

print(
    json.dumps(
        {
            "checks": counts,
            "total": sum(counts.values()),
            "failures": errors,
            "application_tests_run": False,
        },
        ensure_ascii=False,
        indent=2,
    )
)
sys.exit(1 if errors else 0)
