"""Second stage of the answer (on since 2026-12-10; CROP_ANSWER_STAGE2=0 switches it off).

The first stage is unchanged: the model selects verified results and the host assembles the answer from them. That
assembled answer is complete and verified, and it stays the fallback. In the second stage the model reads the whole
assembled answer, with the host's conclusion sentence in it, and writes it once more as one coherent reply. The host
then checks the rewritten text against the assembled answer and keeps the assembled answer when the check fails:

- every number of the rewritten text is a number of the assembled answer or of the request, with the same decimals,
- every date and every county of the rewritten text is one of the assembled answer or of the request,
- every table row of the assembled answer is still there unchanged,
- every value the assembled answer prints in bold is still there.

The check covers numbers, dates, names and tables. Which number belongs to which statement is the model's reading.
"""
import json
import os
import re

from Agents import Answer_Wording as wording

INSTRUCTIONS = (
    'You receive a user request and the verified answer that the host assembled for it from tool results. '
    'Write that answer once more as one coherent, natural reply to the request. You change order and wording, never content.\n'
    '- The first sentence answers what the request asks. When what was asked cannot be given, the first sentence says so and gives the reason stated in the verified answer.\n'
    '- Use only what the verified answer states. Add no number, date, place, cause, advice or claim of your own, and compute nothing: no sum, difference, ratio, rounding or unit conversion. '
    'Copy every number exactly as printed, with its unit. Write counts of things you enumerate as words.\n'
    '- Keep every value and every stated limit of the verified answer. Keep each table unchanged, row for row. Keep the bold marks of the values.\n'
    '- The conclusion sentences of the verified answer are computed from the data and are final: do not dispute, weaken or reverse them. '
    'When another sentence of the verified answer disagrees with a conclusion, keep the conclusion and keep from the other sentence only the fact it states about what a result covers.\n'
    '- Say each thing once. Leave out headings such as "Incomplete requested outputs", sentences that only describe the layout, and words about tools, selections or the host.\n'
    '- Write in the language of the verified answer. Return the reply text only, in the answer field.'
)
FORMAT = {'type': 'json_schema', 'json_schema': {'name': 'crop_answer_final_v1', 'strict': True, 'schema': {
    'type': 'object', 'additionalProperties': False, 'required': ['answer'], 'properties': {'answer': {'type': 'string'}}}}}

_MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
_BOLD = re.compile(r'\*\*(.+?)\*\*', re.S)


def enabled():
    return os.getenv('CROP_ANSWER_STAGE2', '').strip() != '0'


def _dates(text):
    """The dates of a text as (year, month, day) with None for a part that is not written."""
    out = set()
    for token in wording._DATE.findall(text or ''):
        iso = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', token)
        if iso:
            out.add(tuple(int(x) for x in iso.groups())); continue
        month = re.search(r'[A-Za-z]{3}', token)
        numbers = [int(x) for x in re.findall(r'\d+', token)]
        if not month:
            out.add((numbers[0], None, None)); continue
        year = next((n for n in numbers if n > 999), None)
        day = next((n for n in numbers if n <= 31), None)
        out.add((year, _MONTHS[month.group(0).lower()], day))
    return out


def _date_known(date, known):
    return any(all(a is None or a == b for a, b in zip(date, other)) for other in known)


def _numbers(text):
    return {(abs(value), decimals) for value, decimals in wording._numbers(wording._DATE.sub(' ', text or ''))}


def problems(final, assembled, request_text=''):
    """Why the rewritten text may not replace the assembled answer; empty when it may."""
    out = []
    final = str(final or '').strip()
    if not final or '```' in final:
        return ['empty_or_code']
    basis = f'{assembled}\n{request_text or ""}'
    foreign = sorted(_numbers(final) - _numbers(basis))
    if foreign:
        out.append('number_not_in_answer:' + ','.join(f'{value:.{decimals}f}' for value, decimals in foreign[:5]))
    known = _dates(basis)
    if any(not _date_known(date, known) for date in _dates(final)):
        out.append('date_not_in_answer')
    plain = basis.casefold()
    if any(name.casefold() not in plain for name in wording._COUNTY.findall(final)):
        out.append('county_not_in_answer')
    lines = {line.strip() for line in final.splitlines()}
    if any(line.strip() not in lines for line in assembled.splitlines() if line.lstrip().startswith('|')):
        out.append('table_changed')
    kept, low = _numbers(final), final.casefold()
    for span in _BOLD.findall(assembled):
        values = _numbers(span)
        if values - kept or (not values and len(span.split()) <= 3 and span.casefold() not in low):
            out.append('bold_value_missing:' + ' '.join(span.split())[:40]); break
    return out


def compose(host, client, model, request_text, assembled, closing=None):
    """(text, status): the rewritten answer when it passes the check, else the assembled answer.
    A closing question of the host is not given to the model: it is taken off first and put back at the end."""
    body, tail = assembled, ''
    for line in [closing] if closing else []:
        if body.rstrip().endswith(line):
            body, tail = body.rstrip()[:-len(line)].rstrip(), '\n\n' + line
    try:
        from Agents.Codex_CLI_Chat_Backend import CODEX_BACKEND, backend_name
        extra = {} if backend_name() == CODEX_BACKEND else {'reasoning_effort': 'none'}
        response = host._create_model_completion(client, model=model, response_format=FORMAT, max_completion_tokens=2000, messages=[
            {'role': 'system', 'content': INSTRUCTIONS},
            {'role': 'user', 'content': json.dumps({'request': request_text, 'verified_answer': body}, ensure_ascii=False)}], **extra)
        if response.choices[0].finish_reason != 'stop':
            return assembled, 'incomplete'
        final = str(json.loads(response.choices[0].message.content or '').get('answer') or '').strip()
    except Exception as error:
        from pipeline_cost_guard import reraise_cost_limit
        reraise_cost_limit(error)
        return assembled, 'error:' + type(error).__name__
    found = problems(final, body, request_text)
    if found:
        return assembled, 'rejected:' + ';'.join(found)
    return final + tail, 'rewritten'
