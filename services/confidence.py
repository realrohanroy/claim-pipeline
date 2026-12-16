"""Per-field confidence from token logprobs.

For each value in the model's JSON reply, confidence is exp(mean logprob) of
the reply tokens that overlap the value's characters: the model's average
probability for the tokens it wrote for that value. It measures how sure the
model was of what it wrote, not whether the value is correct; the eval suite
reports how well it separates right from wrong fields.
"""

import json
import math

_decoder = json.JSONDecoder()


def value_spans(text: str) -> dict[str, tuple[int, int]]:
    """Character span of every value in a JSON object, keyed by path like "items[0].amount"."""
    spans: dict[str, tuple[int, int]] = {}

    def skip(i):
        while i < len(text) and text[i] in " \t\r\n":
            i += 1
        return i

    def value(i, path):
        i = skip(i)
        start = i
        if text[i] == "{":
            i = skip(i + 1)
            while text[i] != "}":
                key, i = json.decoder.scanstring(text, i + 1)
                i = skip(i)
                assert text[i] == ":"
                i = value(i + 1, f"{path}.{key}" if path else key)
                i = skip(i)
                if text[i] == ",":
                    i = skip(i + 1)
            end = i + 1
        elif text[i] == "[":
            i, k = skip(i + 1), 0
            while text[i] != "]":
                i = skip(value(i, f"{path}[{k}]"))
                k += 1
                if text[i] == ",":
                    i = skip(i + 1)
            end = i + 1
        else:
            _, end = _decoder.raw_decode(text, i)
        if path:
            spans[path] = (start, end)
        return end

    value(0, "")
    return spans


def field_confidence(text: str, logprobs: list[tuple[str, float]] | None) -> dict[str, float]:
    """{path: confidence in [0, 1]}; empty if there are no logprobs or the tokens do not rebuild the text."""
    if not logprobs or "".join(t for t, _ in logprobs) != text:
        return {}
    try:
        spans = value_spans(text)
    except (ValueError, AssertionError, IndexError):
        return {}
    bounds, pos = [], 0
    for token, lp in logprobs:
        bounds.append((pos, pos + len(token), lp))
        pos += len(token)
    out = {}
    for path, (a, b) in spans.items():
        lps = [lp for s, e, lp in bounds if s < b and a < e]
        if lps:
            out[path] = round(math.exp(sum(lps) / len(lps)), 4)
    return out
