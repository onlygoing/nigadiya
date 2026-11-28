from app.export import to_json, to_markdown


def test_matrix_statuses(report):
    statuses = {row.criterion_id: row.status for row in report.rows}
    assert statuses == {
        "C-01": "conflict",
        "C-02": "partial",
        "C-03": "confirmed",
        "C-04": "partial",
        "C-05": "confirmed",
    }


def test_conflict_keeps_both_values_with_sources(report):
    contradiction = next(c for c in report.contradictions if c.criterion_id == "C-01")
    values = sorted(fact.value for fact in contradiction.values)
    assert values == [1480000.0, 1500000.0]
    assert len({fact.source.label() for fact in contradiction.values}) == 2


def test_no_fabricated_values(report):
    for row in report.rows:
        for facts in row.findings.values():
            for fact in facts:
                assert fact.source.fragment
                assert fact.source.page >= 1


def test_rule_results(report):
    results = {row.criterion_id: row.rule_result for row in report.rows}
    assert results["C-01"] == "unknown"
    assert results["C-02"] == "pass"
    assert results["C-03"] == "pass"
    assert results["C-04"] == "unknown"
    assert results["C-05"] == "pass"


def test_calculation_is_traceable(report):
    calc = next(c for c in report.calculations if c.criterion_id == "C-05")
    assert calc.inputs == {"confirmed_lines": 19.0, "total_lines": 20.0}
    assert calc.sources == {"confirmed_lines": "act (p.1)", "total_lines": "act (p.1)"}
    assert abs(calc.value - 0.95) < 1e-9
    assert calc.compare_result == "pass"


def test_gaps_for_missing_roles(report):
    gap_roles = {(g.criterion_id, g.role) for g in report.gaps}
    assert ("C-02", "invoice_quantity") in gap_roles
    assert any(kind == "missing_evidence" for kind in {g.kind for g in report.gaps})


def test_export_contains_sources_and_no_verdict(report):
    markdown = to_markdown(report)
    assert "C-01" in markdown and "p.2" in markdown
    assert "| Found | Where |" in markdown
    assert "не соответствует" not in markdown.lower()
    payload = to_json(report)
    assert '"criteria_set_id": "criteria-demo-01"' in payload
