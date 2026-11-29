"""Local workbook audit; identities stay in memory and microdata stays ignored.

Run: uv run --no-project --python .venv312 python -m backend.ml.audit_real_401
"""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import hashlib
import json
import re
import unicodedata
import warnings
import zipfile

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
DOMAINS = ('gm', 'fm', 'sh', 'rl', 'el', 'cog', 'se')
MATRICES = ('AGE 3.1 - 4.0', 'AGE 4.1 - 5.0', 'AGE 5.1 - 5.11')


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value or '')).casefold() if c.isalnum())


def learner_hash(name: str) -> str:
    """Exact normalized surname-first name; never use shared/placeholder LRNs."""
    identity = normalize(name)
    if not identity:
        raise ValueError('Missing learner identity (value withheld)')
    return hashlib.sha256(('ames:learner:v1:' + identity).encode('utf-8')).hexdigest()


def age_months(value):
    # Workbook ages are years.months strings, never fractional years.
    match = re.fullmatch(r'(\d+)\.(\d{1,2})', str(value).strip())
    if not match or int(match[2]) > 11:
        raise ValueError('Invalid years.months age (value withheld)')
    return int(match[1]) * 12 + int(match[2])


def main():
    assert age_months('5.10') == 70 and age_months('5.1') == 61
    raw = ROOT / 'raw_data'
    working = raw / 'audit_401_work'
    working.mkdir(exist_ok=True)
    for i, archive in enumerate(sorted(raw.glob('*.zip'))):
        destination = working / f'archive_{i}'
        with zipfile.ZipFile(archive) as zipped:
            for member in zipped.infolist():
                target = (destination / member.filename).resolve()
                if not target.is_relative_to(destination.resolve()):
                    raise ValueError('Unsafe archive path')
                if member.filename.lower().endswith('.xlsx') and not member.is_dir():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zipped.read(member))
    paths = sorted(working.glob('archive_*' + '/**/*.xlsx')) + sorted(raw.glob('*.xlsx'))
    observations = []
    inventory = []
    matrices = defaultdict(Counter)
    matrix_details = {}
    warnings.filterwarnings('ignore', category=UserWarning, module='openpyxl')
    for index, path in enumerate(paths):
        try:
            book = load_workbook(path, data_only=True, read_only=True)
        except (zipfile.BadZipFile, OSError):
            inventory.append({'workbook': index, 'invalid': True})
            continue
        entry = {'workbook': index, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'periods': {}}
        for tab in MATRICES:
            if tab not in book.sheetnames:
                continue
            values = list(book[tab].iter_rows(max_row=100, max_col=24, values_only=True))
            signature = hashlib.sha256(json.dumps(values, default=str).encode()).hexdigest()
            matrices[tab][signature] += 1
            scores = [(r[21], r[22], r[23]) for r in values[3:] if len(r) >= 24 and isinstance(r[21], (int, float))]
            maxima = [max(r[c] for r in values[3:] if isinstance(r[c], (int, float))) for c in (1,4,7,10,13,16,19)]
            matrix_details[tab + ':' + signature[:12]] = {'domain_maxima': maxima, 'attainable_sum_max': sum(maxima), 'standard_table_max': max(scores) if scores else None}
            matrix_details[tab + ':' + signature[:12]]['at_attainable_ceiling'] = next((r for r in scores if r[0] == sum(maxima)), None)
        for period in ('PR', 'M', 'PO'):
            if period not in book.sheetnames:
                continue
            sheet = book[period]
            cells = list(sheet.iter_rows(max_row=43, max_col=28, values_only=True))
            def cell(r, c):
                return cells[r - 1][c - 1] if r <= len(cells) else None
            headers = [str(cell(12, c) or '').strip().casefold() for c in range(1, 29)]
            try:
                sex_col = next(c + 1 for c, h in enumerate(headers) if h in ('gender', 'sex'))
                age_col = next(c + 1 for c, h in enumerate(headers) if 'age (y.m)' in h)
                name_col = next(c + 1 for c, h in enumerate(headers) if 'name of pupil' in h)
                lrn_col = next(c + 1 for c, h in enumerate(headers) if h == 'lrn')
                scaled_cols = [c + 1 for c, h in enumerate(headers) if h == 'scaled score']
                std_col = next(c + 1 for c, h in enumerate(headers) if 'standard' in h and 'score' in h)
            except StopIteration:
                entry['periods'][period] = {'unsupported_layout': True}
                continue
            assert len(scaled_cols) == 7
            count = 0
            incomplete = 0
            for r in range(14, 44):
                name = normalize(cell(r, name_col))
                if not name:
                    continue
                sex = str(cell(r, sex_col) or '').strip().upper()
                scores = [cell(r, c) for c in scaled_cols]
                std = cell(r, std_col)
                age = cell(r, age_col)
                if sex not in ('LALAKI', 'BABAE') or age is None or not all(isinstance(v, (int, float)) for v in scores + [std]):
                    incomplete += 1
                    continue
                months = age_months(age)
                birth, tested = cell(r, age_col - 2), cell(r, age_col - 1)
                date_age = None
                if hasattr(birth, 'year') and hasattr(tested, 'year'):
                    date_age = (tested.year - birth.year) * 12 + tested.month - birth.month - (tested.day < birth.day)
                lrn = str(cell(r, lrn_col) or '').strip()
                if lrn.endswith('.0'):
                    lrn = lrn[:-2]
                lrn = lrn if re.fullmatch(r'\d{12}', lrn) else ''
                total = cell(r, std_col - 1)
                interpretation = str(cell(r, std_col + 1) or '').strip()
                observations.append({'workbook': index, 'date_age': date_age, 'name': name, 'lrn': lrn, 'period': period, 'sex': sex, 'age': months,
                                     'scores': scores, 'sum': total, 'std': std, 'interpretation': interpretation})
                count += 1
            entry['periods'][period] = {'complete_rows': count, 'incomplete_rows': incomplete, 'sex_column': sex_col, 'age_column': age_col}
        inventory.append(entry)
        book.close()
    # Names define identity; shared/placeholder LRNs must not merge different names.
    parents = list(range(len(observations)))
    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    seen = {}
    for i, record in enumerate(observations):
        for key in [('name', record['name'])]:
            if key in seen:
                parents[root(i)] = root(seen[key])
            seen[key] = i
    groups = defaultdict(list)
    for i, record in enumerate(observations):
        groups[root(i)].append(record)
    paired = []
    paired_hashes = {}
    conflicts = 0
    conflict_details = []
    duplicate_rows = 0
    transitions = Counter()
    period_classes = defaultdict(Counter)
    paired_checks = Counter()
    excluded = Counter()
    for records in groups.values():
        periods = {}
        for period in ('PR', 'M', 'PO'):
            candidates = [r for r in records if r['period'] == period]
            unique = {}
            for candidate in candidates:
                comparable = {k:v for k,v in candidate.items() if k not in ('name', 'lrn', 'workbook', 'date_age')}
                if comparable not in [{k:v for k,v in previous.items() if k not in ('name', 'lrn', 'workbook', 'date_age')} for previous in unique.values()]:
                    unique[len(unique)] = candidate
            duplicate_rows += len(candidates) - len(unique)
            if len(unique) > 1:
                conflicts += 1
                conflict_details.append({'period': period, 'variant_count': len(unique), 'differing_fields': [k for k in ('sex', 'age', 'scores', 'sum', 'std', 'interpretation') if len({str(r[k]) for r in unique.values()}) > 1]})
            if unique:
                periods[period] = candidates[-1]
                period_classes[period][periods[period]['interpretation']] += 1
        if 'PR' not in periods or 'PO' not in periods:
            excluded['missing_complete_' + '_'.join(p for p in ('PR', 'PO') if p not in periods)] += 1
            continue
        pr, po = periods['PR'], periods['PO']
        paired_checks['sex_disagreements_pre_post'] += pr['sex'] != po['sex']
        paired_checks['pre_age_outside_37_71_months'] += not 37 <= pr['age'] <= 71
        paired_checks['post_age_outside_37_71_months'] += not 37 <= po['age'] <= 71
        for label, observation in (('pre', pr), ('post', po)):
            paired_checks[label + '_age_date_mismatches'] += observation['date_age'] is not None and observation['age'] != observation['date_age']
            paired_checks[label + '_missing_age_dates'] += observation['date_age'] is None
            paired_checks[label + '_sum_mismatches'] += sum(observation['scores']) != observation['sum']
        row = {'sex': pr['sex'], 'pr_age_months': pr['age'], 'pr_is_5plus': int(pr['age'] >= 60)}
        row.update({f'pr_{d}_scaled': v for d, v in zip(DOMAINS, pr['scores'])})
        row.update(pr_sum=pr['sum'], pr_std=pr['std'])
        row.update({f'po_{d}_scaled': v for d, v in zip(DOMAINS, po['scores'])})
        row['po_std'] = po['std']
        paired.append(row)
        paired_hashes[id(row)] = learner_hash(pr['name'])
        transitions[(pr['interpretation'], po['interpretation'])] += 1
    lrn_names = defaultdict(set)
    for observation in observations:
        if observation['lrn']:
            lrn_names[observation['lrn']].add(observation['name'])
    report = {'workbooks': inventory, 'grading_matrices': {k:dict(v) for k,v in matrices.items()},
              'lrns_shared_by_different_names': sum(len(names) > 1 for names in lrn_names.values()),
              'dedup_policy': 'Exact normalized name; LRN corroboration only, never merges different names. Last complete occurrence wins (sorted archive paths, standalone files last), matching legacy extractor policy; source conflicts remain a research limitation.',
              'conflicts': conflict_details,
              'matrix_details': matrix_details, 'complete_observations': len(observations), 'unique_learners': len(groups),
              'duplicate_period_rows': duplicate_rows, 'conflicting_learner_periods': conflicts, 'paired_count': len(paired),
              'period_interpretations': {k:dict(v) for k,v in period_classes.items()},
              'paired_transitions': [{'pre': k[0], 'post': k[1], 'count':v} for k,v in sorted(transitions.items())]}
    report['paired_validation'] = dict(paired_checks)
    report['excluded_from_pairing'] = dict(excluded)
    data = ROOT / 'data'
    data.mkdir(exist_ok=True)
    report_path = data / 'real_401_audit.json'
    report['distributions'] = {k:dict(sorted(Counter(str(r[k]) for r in paired).items())) for k in paired[0]} if paired else {}
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('workbooks', 'distributions', 'grading_matrices', 'conflicts', 'matrix_details')}, indent=2))
    if len(paired) != 401:
        raise ValueError('Pair count/conflicts need review; aggregate audit written, training CSV withheld')
    assert all(86 <= r['po_std'] <= 117 for r in paired)
    assert not paired_checks['pre_sum_mismatches'] and not paired_checks['post_sum_mismatches']
    # Sorting uses only nonidentifying values; source order and identity linkage are discarded.
    paired.sort(key=lambda r: tuple(str(v) for v in r.values()))
    with (data / 'real_401_paired.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(paired[0]))
        writer.writeheader()
        writer.writerows(paired)
    report['csv_sha256'] = hashlib.sha256((data / 'real_401_paired.csv').read_bytes()).hexdigest()
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    # Row-aligned hashes remain private, alongside the unchanged verified CSV.
    (data / 'real_401_identity_hashes.json').write_text(json.dumps({
        'csv_sha256': report['csv_sha256'],
        'learner_hashes': [paired_hashes[id(row)] for row in paired],
    }, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
