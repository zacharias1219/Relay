from analysis.check_page import check

RESULTS = {"policies": [{"display": "$0.000361", "ci": "[80.0%, 97.5%]", "n": 40}], "run": "r001"}


def test_sourced_numbers_pass():
    assert check("P: $0.000361 [80.0%, 97.5%] n 40, run r001.", RESULTS) == []


def test_a_wrong_number_is_caught_even_if_it_is_a_substring():
    assert check("cost 361", RESULTS) == ["361"]      # inside $0.000361
    assert check("0.0%", RESULTS) == ["0.0%"]         # inside 80.0%
    assert check("solved 4", RESULTS) == ["4"]        # inside 40
