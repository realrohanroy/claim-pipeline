import json
import math

from services.confidence import field_confidence, value_spans


def test_value_spans_cover_nested_values():
    text = json.dumps({"items": [{"name": "Room", "amount": 100.0}], "total_amount": None, "x": "a,b"}, indent=2)
    spans = value_spans(text)
    assert text[slice(*spans["items[0].name"])] == '"Room"'
    assert text[slice(*spans["items[0].amount"])] == "100.0"
    assert text[slice(*spans["total_amount"])] == "null"
    assert text[slice(*spans["x"])] == '"a,b"'
    assert text[slice(*spans["items[0]"])].startswith("{")


def test_confidence_is_mean_token_probability_of_the_value():
    text = '{"a": "xy", "b": 1}'
    tokens = [('{"', 0.0), ("a", 0.0), ('": "', 0.0), ("x", -1.0), ("y", -3.0), ('", "', 0.0),
              ("b", 0.0), ('": ', 0.0), ("1", 0.0), ("}", 0.0)]
    conf = field_confidence(text, tokens)
    # the "x" and "y" tokens overlap the value "xy"; so do the quote tokens around it (logprob 0)
    assert conf["a"] == round(math.exp((0 - 1 - 3 + 0) / 4), 4)
    assert conf["b"] == 1.0


def test_confidence_is_empty_when_tokens_do_not_match_text():
    assert field_confidence('{"a": 1}', [("{", 0.0)]) == {}
    assert field_confidence('{"a": 1}', None) == {}
    assert field_confidence("not json", [("not json", 0.0)]) == {}
