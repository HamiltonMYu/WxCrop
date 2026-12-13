"""Bounded, read-only point queries of the frozen statewide source comparison.

Publication is a completed offline comparison, never a claim of current upstream
truth. Sorted Parquet row groups avoid loading a statewide year on parcel clicks.
"""
from __future__ import annotations
from bisect import bisect_left
from collections import OrderedDict
from datetime import date
from pathlib import Path
import hashlib
import json
import threading

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = ROOT / 'runtime/crop_source_comparison'
_LOCK = threading.RLock()
_FILES = OrderedDict()
_VERIFIED = OrderedDict()


def _signature(path):
    s = path.stat()
    return (str(path.resolve()), s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)


def _verify(path, expected):
    key = (_signature(path), expected)
    if key not in _VERIFIED:
        with path.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
                raise ValueError('Published comparison or map artifact changed; revalidation required')
        _VERIFIED[key] = True
        while len(_VERIFIED) > 32:
            _VERIFIED.popitem(last=False)


def _manifest(root):
    path = root / 'manifest.json'
    if not path.exists():
        return None
    m = json.loads(path.read_text())
    if m.get('status') != 'published_offline_comparison':
        return None
    return m


def _freshness(manifest, state_path=None):
    """Monitoring since publication is advisory; it cannot prove source identity."""
    state_path = Path(state_path or ROOT / 'runtime/crop_source_audit.json')
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    before = manifest.get('monitor_revisions_at_publication', {})
    now = state.get('sources', {})
    changed = [k for k, v in before.items() if now.get(k, {}).get('revision') not in (None, v)]
    return {'basis': 'frozen_offline_snapshot', 'current_upstream_identity_verified': False,
            'changed_since_publication': changed,
            'monitor_errors': state.get('last_errors', {}),
            'notice': 'Sources changed since publication; comparison awaits refresh.' if changed else
                      'Frozen source comparison; metadata monitoring does not establish current ground truth.'}


def get_status(*, root=None):
    root = Path(root or DEFAULT_ROOT)
    m = _manifest(root)
    if m is None:
        return {'status': 'not_published', 'available': False}
    return {'status': m['status'], 'available': True, 'published_at': m['published_at'],
            'map_years': m['map_years'], 'map_parcel_year_rows': m['map_parcel_year_rows'],
            'comparison_rows': m['comparison_rows'], 'counties': 67,
            'resolution_m': 30, 'freshness': _freshness(m),
            'independent_validation': False, 'production_value_validated': False,
            'report_url': '/source-validation/statewide/report.html'}


def _safe_path(root, relative):
    path = (root / relative).resolve()
    if root.resolve() not in path.parents:
        raise ValueError('Invalid comparison artifact path')
    return path


def _read_point(path, entry, parcel_id):
    import pyarrow.parquet as pq
    key = (_signature(path), entry['sha256'])
    _verify(path, entry['sha256'])
    if key not in _FILES:
        p = pq.ParquetFile(path, memory_map=False)
        column = p.schema.names.index('ALG_ID')
        maxima = [p.metadata.row_group(i).column(column).statistics.max for i in range(p.num_row_groups)]
        _FILES[key] = (p, maxima)
        while len(_FILES) > 2:
            _, (old, _) = _FILES.popitem(last=False)
            old.close()
    p, maxima = _FILES[key]
    _FILES.move_to_end(key)
    group = bisect_left(maxima, parcel_id)
    if group == len(maxima):
        return None
    table = p.read_row_group(group, use_threads=False)
    # Publication checks unique sorted IDs; one row group contains at most 512.
    ids = table['ALG_ID'].to_pylist()
    offset = bisect_left(ids, parcel_id)
    if offset >= len(ids) or ids[offset] != parcel_id:
        return None
    return table.slice(offset, 1).to_pylist()[0]


def get_comparison(parcel_id, target_date, base_year=None, *, root=None, registry_path=None):
    from Agents.FSAID_Source_Registry import select_source, REGISTRY_PATH
    parsed = date.fromisoformat(str(target_date))
    parcel_id = str(parcel_id).strip()
    if not parcel_id or len(parcel_id) > 128:
        raise ValueError('A parcel ID of at most 128 characters is required')
    base_year = int(base_year) if base_year is not None else select_source(parsed).base_year
    root = Path(root or DEFAULT_ROOT)
    m = _manifest(root)
    result = {'parcel_id': parcel_id, 'year': parsed.year, 'base_year': base_year,
              'target_date': parsed.isoformat(), 'available': False,
              'independent_validation': False, 'production_value_validated': False}
    if m is None:
        return dict(result, status='not_published')
    result['freshness'] = _freshness(m)
    entry = m['partitions'].get(f'{base_year}:{parsed.year}')
    if entry is None:
        return dict(result, status='year_or_version_not_audited', missing_is_zero=False)
    registry_path = Path(registry_path or REGISTRY_PATH)
    with _LOCK:
        _verify(registry_path, m['registry_sha256'])
        source = m['map_sources'][str(base_year)]
        source_path = _safe_path(registry_path.parent, source['artifact'])
        _verify(source_path, source['sha256'])
        row = _read_point(_safe_path(root, entry['path']), entry, parcel_id)
    if row is None:
        return dict(result, status='parcel_not_in_audited_version', missing_is_zero=False)
    def composition(raw):
        return [{'code': int(k), 'label': m['class_names'].get(str(k), f'CDL {k}'), 'fraction': v}
                for k, v in sorted(json.loads(raw).items(), key=lambda kv: -kv[1])]
    def source(kind):
        return {'valid_coverage': row[f'{kind}_valid_coverage'],
                'composition': composition(row[f'{kind}_composition']),
                'compatible_fraction': row[f'{kind}_compatible_fraction']}
    cdl = source('cdl')
    cdl.update(status=row['cdl_status'], year=parsed.year, resolution_m=30)
    csb = source('csb') if row['csb_available'] else None
    if csb is not None:
        csb.update(window=row['csb_window'], independent_of_cdl=False,
                   overlap_invalid=row['csb_overlap_invalid'], geometry_flag=row['csb_geometry_flag'])
    return dict(result, available=True, status='available',
                comparison_sha256=entry['source_audit_sha256'],
                fsaid={'crop': row['Crop'], 'county': row['COUNTY'], 'base_year': base_year,
                       'temporal_proxy': row['fsaid_temporal_proxy'], 'label_uses_cdl': row['fsaid_label_uses_cdl']},
                cdl=cdl, csb=csb, comparison_status=row['fsaid_cdl_status'],
                mapping_specificity=row['mapping_specificity'], flags=json.loads(row['flags']),
                screen={'threshold': .8, 'cdl_cover_supported': row['cdl_cover_screen_pass'],
                        'three_source_cover_supported': row['three_source_cover_screen_pass'],
                        'meaning': 'Coverage and label compatibility, not accuracy or loss probability'},
                exclusions_are_zero_loss=False)


TOOL = {'type': 'function', 'function': {
    'name': 'crop_source_comparison',
    'description': 'Read frozen annual FSAID/CDL/CSB comparison for one parcel and date. Local, bounded lookup; no downloads. Includes crop fractions, missing coverage, temporal proxies and conflicts; not crop-state ground truth or economic value.',
    'parameters': {'type': 'object', 'properties': {
        'parcel_id': {'type': 'string', 'description': 'FSAID ALG_ID; use the selected parcel ID when relevant'},
        'target_date': {'type': 'string', 'format': 'date'},
        'base_year': {'type': 'integer', 'description': 'Optional FSAID base year; omit to follow date routing'}},
        'required': ['parcel_id', 'target_date'], 'additionalProperties': False}}}
INSTRUCTIONS = '''Use crop_source_comparison to retrieve annual source composition for a parcel and explicit date, including the currently selected map parcel. Keep FSAID crop labels and annual CDL fractions separate. A frozen statewide comparison is available for its listed years/versions; it is distinct from the metadata ingest receipt scopes. Missing CSB coverage is unknown, not zero loss or proof FSAID is wrong. CSB and CDL are dependent evidence. Cross-year differences may be rotation or land-use change. Coverage screening does not validate maturity, production value, accuracy, or loss probability. If sources changed since publication, disclose that refresh is pending.'''
