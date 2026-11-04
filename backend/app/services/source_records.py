"""Conservative source-table preservation without domain-specific ID prefixes."""
import re


def table_records(layout):
    records = []
    headers = None
    current = None
    positions = None
    for line in layout.splitlines():
        cells = re.split(r'\s{2,}|\s*\|\s*', line.strip().strip('|'))
        lowered = [re.sub(r'[^a-z]', '', cell.casefold()) for cell in cells]
        if len(cells) >= 2 and lowered[0] in ('id', 'identifier', 'recordid', 'code'):
            specification_columns = {'pagetemplate', 'screentemplate', 'testcase', 'expectedresult', 'acceptancecriterion', 'requirement', 'requirementdescription', 'riskdecision', 'mitigationdecisionowner', 'opendecision', 'assumptiondependency'}
            is_screen_table = any(value in ('page', 'screen') for value in lowered[1:]) and any(value in ('section', 'purpose', 'route') for value in lowered[1:])
            if is_screen_table or any(value in specification_columns for value in lowered[1:]) or any(re.search(r'requirement|priority|rationale|acceptance criterion', label, re.I) for label in cells[1:]):
                headers = None
                current = None
                continue
            headers = cells
            positions = None if '|' in line else [line.index(cell) for cell in cells]
            current = None
            continue
        if not headers:
            continue
        if not line.strip() or re.match(r'^\s*(?:\d+(?:\.\d+)*\s+[A-Za-z]|Appendix\b|#{1,6}\s)', line):
            headers = None
            current = None
            continue
        if positions and current and line.startswith(' ') and line[:positions[1]].strip() == '':
            for index, label in enumerate(headers[1:], 1):
                end = positions[index + 1] if index + 1 < len(positions) else len(line)
                value = line[positions[index]:end].strip()
                if value:
                    current['fields'][label] = (current['fields'].get(label, '') + ' ' + value).strip()
            continue
        if len(cells) >= 2 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', cells[0]):
            current = {'id': cells[0], 'fields': dict(zip(headers[1:], cells[1:]))}
            records.append(current)
    return records


def validate_records(fixtures, source_records):
    """Require source records in one collection; preserve fields verbatim."""
    for source in source_records:
        matches = [(name, row) for name, rows in fixtures['collections'].items()
                   if isinstance(rows, list) for row in rows if isinstance(row, dict)
                   and str(row.get('id')) == source['id']]
        if not matches:
            raise ValueError('Mock fixtures omitted supplied SRS record: ' + source['id'])
        if len(matches) != 1:
            raise ValueError('Ambiguous source record identity: ' + source['id'])
        row = matches[0][1]
        title_label = next((label for label in source['fields'] if re.sub(r'[^a-z0-9]', '', label.casefold()).endswith('title')), None)
        title_label = title_label or next((label for label in source['fields'] if re.sub(r'[^a-z0-9]', '', label.casefold()).endswith('name')), None)
        for label, value in source['fields'].items():
            key = re.sub(r'[^a-z0-9]', '', label.casefold())
            title = label == title_label
            target = 'title' if title else next((existing for existing in row if re.sub(r'[^a-z0-9]', '', existing.casefold()) == key), label)
            row[target] = value
