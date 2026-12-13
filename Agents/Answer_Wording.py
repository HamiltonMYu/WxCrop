"""Shared wording rules of the host-written answer text: how a number is shown, and what the request asked for,
so the opening sentence states that first.

Numbers (user rule 2026-12-09): a value is shown as the tools return it, to at most three decimals. A fraction is
shown as a percentage with one decimal, which is three decimals of the fraction.

What the request asks for is not guessed from its words by the host. The model, which reads the request, names it as one
of ASKED in its answer selection. For those kinds the host writes the opening sentence and computes its conclusion from the
verified values. For anything else the model chooses 'other' and writes the opening sentence itself; the host then checks
every number and county name of that sentence against the selected verified results (verified_opening) and drops the
sentence when the check fails. A number the model computed is accepted only as the difference, sum or ratio of two shown
values that stand in the same sentence, so the reader sees what it was computed from.
"""
from __future__ import annotations

import re


def shown(value) -> str:
    """A number to at most three decimals, without trailing zeros."""
    return f'{round(float(value), 3) + 0.0:.10g}'


def grouped(value) -> str:
    """A count or an amount with thousands separators: a whole number as it is, any other number to at most three decimals."""
    if isinstance(value, float):
        text = f'{round(value, 3) + 0.0:,.3f}'.rstrip('0').rstrip('.')
        return '0' if text in ('-0', '') else text
    return f'{value:,}'


def pct(fraction) -> str:
    """A fraction as a percentage with one decimal."""
    return f'{100 * float(fraction):.1f}%'


def mid(label: str) -> str:
    """A label inside a sentence: its first letter in lower case, unless the label starts with an acronym."""
    return label[0].lower() + label[1:] if len(label) > 1 and label[1].islower() else label


# What a request can ask for first. 'value' is the reading, index, tier or loss itself.
ASKED = ('value', 'highest', 'lowest', 'count', 'data_source', 'display_level', 'payout_probability', 'peak_day',
         'grid_resolution', 'first_date', 'forecast_range', 'crop_class', 'other')
CATALOG_FACTS = {'grid_resolution': 'resolution', 'data_source': 'source', 'forecast_range': 'forecast', 'first_date': 'begin'}


def asked_of(draft):
    """The kind the model named in its answer selection, None when the selection carries none (host-made selections)."""
    kind = draft.get('asked') if isinstance(draft, dict) else None
    return kind if kind in ASKED else None


_MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)'
_DATE = re.compile(rf'\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b{_MONTH}\.? \d{{1,2}}(?:st|nd|rd|th)?(?:,? \d{{4}})?\b|\b\d{{1,2}}(?:st|nd|rd|th)? {_MONTH}\.?(?:,? \d{{4}})?\b|\b(?:19|20)\d{{2}}\b')
_NUMBER = re.compile(r'(?<![\w.])[-−]?\d[\d,]*(?:\.\d+)?')
_COUNTY = re.compile(r"\b([A-Z][A-Za-z.\-]+) County\b")      # the last word of the name is enough to find it in the results
OPENING_LIMIT = 400


_UNIT_POWER = re.compile(r'(?<=[A-Za-z])[-−]\d\b')      # the exponent of a unit such as m s-1 is not a number of the sentence


def _numbers(text):
    out = []
    text = _UNIT_POWER.sub(' ', text)
    for token in _NUMBER.findall(text):
        clean = token.replace(',', '').replace('−', '-')
        try:
            out.append((float(clean), len(clean.split('.')[1]) if '.' in clean else 0))
        except ValueError:
            pass
    return out


def _derived(value, decimals, a, b):
    """True when value is the difference, sum or ratio of the two numbers a and b, within the rounding of all three."""
    (x, dx), (y, dy) = a, b
    slack = 0.5 * 10 ** -decimals + 0.5 * 10 ** -dx + 0.5 * 10 ** -dy + 1e-9
    if any(abs(abs(value) - abs(result)) <= slack for result in (x - y, x + y, abs(x) - abs(y), abs(x) + abs(y))):
        return True
    if y != 0 and x != 0:
        ratio = abs(x / y)
        return abs(abs(value) - ratio) <= 0.5 * 10 ** -decimals + 0.01 * ratio + 1e-9      # one percent for the rounding of the two values
    return False


def verified_opening(opening, rendered, request_text=''):
    """The model-written opening sentence when it may open the answer, else None.

    It may open the answer when it is one short line, every number in it is a value shown in the rendered verified results
    (rounded to no more decimals than three), a number the user typed, or the difference, sum or ratio of two such numbers
    that stand in the same sentence, and every county it names appears in those results or in the request. Dates are not
    results. The check covers the numbers and names; the sentence's reasoning is the model's."""
    text = ' '.join(str(opening or '').split())
    if not text or len(text) > OPENING_LIMIT or '|' in text or '```' in text:
        return None
    basis = f'{rendered}\n{request_text or ""}'
    known = [(abs(value), decimals) for value, decimals in _numbers(_DATE.sub(' ', basis))]
    numbers = _numbers(_DATE.sub(' ', text))
    if any(decimals > 3 for _, decimals in numbers):
        return None
    # a number agrees with a shown value when one is the rounding of the other: the results are shown rounded, and the model may hold the unrounded value
    # (a whole number in the results is exact, so only a shown value with decimals is read as a rounding)
    shown_here = [any(abs(abs(value) - other) <= 0.5 * 10 ** -(min(decimals, shown) if shown else decimals) + 1e-9 for other, shown in known) for value, decimals in numbers]
    for index, (value, decimals) in enumerate(numbers):
        if shown_here[index]:
            continue
        operands = [n for other, n in enumerate(numbers) if other != index and shown_here[other]]
        if not any(_derived(value, decimals, a, b) for i, a in enumerate(operands) for j, b in enumerate(operands) if i != j):
            return None
    plain = basis.casefold()
    for name in _COUNTY.findall(text):
        if name.casefold() not in plain:
            return None
    return text
