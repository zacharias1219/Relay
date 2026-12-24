from analysis.check_page import check

RESULTS = {"policies": [{"display": "$0.000361", "ci": "[80.0%, 97.5%]", "n": 40}], "run": "r001"}


def test_sourced_numbers_pass():
    assert check("P: $0.000361 [80.0%, 97.5%] n 40, run r001.", RESULTS) == []


def test_a_wrong_number_is_caught_even_if_it_is_a_substring():
    assert check("cost 361", RESULTS) == ["361"]      # inside $0.000361
    assert check("0.0%", RESULTS) == ["0.0%"]         # inside 80.0%
    assert check("solved 4", RESULTS) == ["4"]        # inside 40


def test_bound_cells_must_match_field_row_and_column():
    from analysis.check_page import check_bound

    r = {"policies": [{"id": "P0", "pass_rate": {"display": "90.0%"}}, {"id": "P1", "pass_rate": {"display": "95.0%"}}]}
    ok = {"k": "policies.0.pass_rate.display", "text": "90.0%", "row": "P0", "col": "pass_rate"}
    assert check_bound([ok], r) == []
    assert check_bound([{**ok, "text": "95.0%"}], r)
    assert check_bound([{**ok, "k": "policies.1.pass_rate.display", "text": "95.0%"}], r)  # P1's value in P0's row
    assert check_bound([{**ok, "col": "cost_per_solved"}], r)
