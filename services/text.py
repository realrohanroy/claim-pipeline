"""Fitting page text into a token budget, without a tokenizer dependency."""

# Rough English-text ratio. Good enough for a budget.
CHARS_PER_TOKEN = 4


def excerpt(text: str, token_budget: int) -> str:
    """The start of the text, cut at a word boundary within the budget.

    Titles and headers that identify a document sit at the top of a page.
    """
    limit = max(0, token_budget) * CHARS_PER_TOKEN
    if len(text) <= limit:
        return text
    cut = text[:limit]
    return cut[: cut.rfind(" ")] if " " in cut else cut


def fit_to_budget(texts: list[str], token_budget: int) -> list[str]:
    """Share one budget across several pages.

    Short pages keep all their text and the room they leave goes to longer
    pages, so a two-page bill next to a short ID card is not cut to half.
    """
    remaining = max(0, token_budget) * CHARS_PER_TOKEN
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    limits = [0] * len(texts)
    for k, i in enumerate(order):
        share = remaining // (len(texts) - k)
        limits[i] = min(len(texts[i]), share)
        remaining -= limits[i]
    return [t if len(t) <= lim else excerpt(t, lim // CHARS_PER_TOKEN) for t, lim in zip(texts, limits)]
