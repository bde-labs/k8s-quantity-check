"""Analyze saved Kubernetes quantities without floating point arithmetic."""
import json
from fractions import Fraction
from typing import Any, Dict, Optional

DECIMAL = {'n': -9, 'u': -6, 'm': -3, '': 0, 'k': 3, 'M': 6, 'G': 9, 'T': 12, 'P': 15, 'E': 18}
BINARY = {c + 'i': (i + 1) * 10 for i, c in enumerate('KMGTPE')}
MESSAGES = {
    'format': 'quantity format is not allowed', 'numeric': 'quantity numeric part is not allowed',
    'suffix': 'quantity suffix is not allowed', 'rounded': 'rounded away from zero at nano or at the digit cap',
    'clamped': 'binary magnitude capped at 9223372036854775807',
    'sub-byte': 'not a whole number of bytes; write Mi or M',
    'millibyte': 'suffix m means millibytes; write Mi or M',
    'unit-mix': 'decimal and binary suffixes on one field',
}
PAIRS = [('k', 'Ki', 'k is 1000 and Ki is 1024'), ('M', 'Mi', 'M is 4.6326% smaller than Mi'), ('G', 'Gi', 'G is 6.8677% smaller than Gi'), ('T', 'Ti', 'T is 9.0505% smaller than Ti'), ('P', 'Pi', 'P is 11.1822% smaller than Pi'), ('E', 'Ei', 'E is 13.2638% smaller than Ei')]


def integer_text(number: int) -> str:
    """Format an integer in small chunks without changing interpreter limits."""
    if number == 0:
        return '0'
    sign = '-' if number < 0 else ''
    number = abs(number)
    chunks = []
    while number:
        number, chunk = divmod(number, 10 ** 9)
        chunks.append(chunk)
    return sign + str(chunks[-1]) + ''.join('%09d' % chunk for chunk in reversed(chunks[:-1]))


def integer_from_digits(digits: str) -> int:
    number = 0
    for start in range(0, len(digits), 9):
        chunk = digits[start:start + 9]
        number = number * 10 ** len(chunk) + int(chunk)
    return number


def render_json(value: Any, level: int = 0) -> str:
    """Match json.dumps(indent=2), including arbitrarily large integers."""
    if isinstance(value, dict):
        if not value:
            return '{}'
        entries = [json.dumps(key) + ': ' + render_json(item, level + 1) for key, item in value.items()]
        return '{\n' + ',\n'.join('  ' * (level + 1) + entry for entry in entries) + '\n' + '  ' * level + '}'
    if isinstance(value, list):
        if not value:
            return '[]'
        return '[\n' + ',\n'.join('  ' * (level + 1) + render_json(item, level + 1) for item in value) + '\n' + '  ' * level + ']'
    if isinstance(value, int) and not isinstance(value, bool):
        return integer_text(value)
    return json.dumps(value)


def power10(n: int) -> Fraction:
    return Fraction(10 ** n, 1) if n >= 0 else Fraction(1, 10 ** -n)


def decimal_text(value: Fraction) -> str:
    sign = '-' if value < 0 else ''
    value = abs(value)
    whole, rem = divmod(value.numerator, value.denominator)
    if not rem:
        return sign + integer_text(whole)
    digits = ''
    while rem:
        digit, rem = divmod(rem * 10, value.denominator)
        digits += str(digit)
    return sign + integer_text(whole) + '.' + digits


def canonical(value: Fraction, fmt: str) -> str:
    if not value:
        return '0'
    if fmt == 'BinarySI' and value.denominator == 1 and abs(value) >= 1024:
        number = abs(value.numerator)
        exponent = 0
        while exponent < 60 and number % 1024 == 0:
            number //= 1024
            exponent += 10
        if exponent:
            signed = -number if value < 0 else number
            return integer_text(signed) + 'KMGTPE'[exponent // 10 - 1] + 'i'
        return integer_text(value.numerator)
    denominator = value.denominator
    twos = fives = 0
    while denominator % 2 == 0:
        twos += 1
        denominator //= 2
    while denominator % 5 == 0:
        fives += 1
        denominator //= 5
    places = max(twos, fives)
    coefficient = value.numerator * 2 ** (places - twos) * 5 ** (places - fives)
    exponent = -places
    while coefficient % 1000 == 0:
        coefficient //= 1000
        exponent += 3
    remainder = exponent % 3
    coefficient *= 10 ** remainder
    exponent -= remainder
    if fmt == 'DecimalExponent':
        suffix = '' if exponent == 0 else 'e' + str(exponent)
    else:
        suffix = {v: k for k, v in DECIMAL.items()}.get(exponent, 'e' + str(exponent))
    return integer_text(coefficient) + suffix



def parse_quantity(text: str) -> Dict[str, Any]:
    if len(text) > 4096:
        return {'error': 'numeric'}
    if not text or any(c not in '+-.0123456789eEinumkKMGTP' for c in text):
        return {'error': 'format'}
    pos = 0
    sign = 1
    if text[pos] in '+-':
        sign = -1 if text[pos] == '-' else 1
        pos += 1
    start = pos
    while pos < len(text) and '0' <= text[pos] <= '9':
        pos += 1
    integer = text[start:pos].lstrip('0') or '0'
    fraction = ''
    has_fraction = pos < len(text) and text[pos] == '.'
    if has_fraction:
        pos += 1
        start_fraction = pos
        while pos < len(text) and '0' <= text[pos] <= '9':
            pos += 1
        fraction = text[start_fraction:pos]
    if pos == start or (pos == start + 1 and text[start:pos] == '.'):
        return {'error': 'numeric'}
    suffix = text[pos:]
    fmt = 'DecimalSI'
    exponent = 0
    if suffix in DECIMAL:
        exponent = DECIMAL[suffix]
    elif suffix in BINARY:
        fmt = 'BinarySI'
        exponent = BINARY[suffix]
    elif suffix[:1] in ('e', 'E') and len(suffix) > 1:
        exp_digits = suffix[1:]
        if exp_digits[:1] in ('+', '-'):
            exp_digits = exp_digits[1:]
        if not exp_digits or any(c < '0' or c > '9' for c in exp_digits):
            return {'error': 'suffix'}
        exponent = integer_from_digits(exp_digits)
        if suffix[1:2] == '-':
            exponent = -exponent
        if abs(exponent) > 4096 or not -(2**63) <= exponent < 2**63:
            return {'error': 'numeric'}
        fmt = 'DecimalExponent'
    else:
        return {'error': 'suffix'}
    parsed_format = fmt
    # Upstream shifted is the stripped integer plus the fraction, so a
    # leading zero on 0.125 stays in the cache check. Do not strip again.
    digits = integer + fraction
    shifted = digits.lstrip('0') or '0'
    coefficient = integer_from_digits(shifted)
    scale = exponent - len(fraction)
    # Apply the decimal digit limit before scale and nano rounding.
    limit = 70 if fmt == 'BinarySI' else 29
    rounded = False
    if len(shifted) > limit:
        drop = len(shifted) - limit
        divisor = 10 ** drop
        coefficient, remainder = divmod(coefficient, divisor)
        if remainder:
            coefficient += 1
            rounded = True
        coefficient *= divisor
    value = Fraction(sign * coefficient, 10 ** len(fraction))
    value *= 2 ** exponent if fmt == 'BinarySI' else power10(exponent)
    nano = abs(value) * 10 ** 9
    if nano.denominator != 1:
        value = Fraction(sign * ((nano.numerator + nano.denominator - 1) // nano.denominator), 10 ** 9)
        rounded = True
    clamped = False
    if fmt == 'BinarySI' and abs(value) > 2**63 - 1:
        value = Fraction(sign * (2**63 - 1))
        clamped = True
    if fmt == 'BinarySI' and 0 < abs(value) < 1:
        fmt = 'DecimalSI'
    precision = 19 - len(integer) - len(fraction)
    keep = False
    if not rounded and not clamped and -(2**63) <= value < 2**63:
        if parsed_format == 'BinarySI':
            precision = 15 - len(integer) - (exponent * 3 // 10) - 1
            keep = not has_fraction and precision > 0 and exponent % 10 == 0 and coefficient & 7 != 0
        else:
            keep = precision > 0 and scale >= -9 and scale % 3 == 0 and not digits.endswith('000') and digits[:1] != '0'
    if text == '0':
        keep = True
    if not value and text != '0':
        keep = False
    return {'value': value, 'canonical': text if keep else canonical(value, fmt), 'format': fmt, 'suffix': suffix, 'rounded': rounded, 'clamped': clamped}


def finding(code: str, message: Optional[str] = None) -> Dict[str, str]:
    return {'code': code, 'message': message or MESSAGES[code]}


def analyze_text(text: str) -> Dict[str, Any]:
    if '\0' in text:
        raise ValueError('unreadable input')
    if text.lstrip().startswith('['):
        depth = 0
        in_string = False
        escape = False
        for c in text:
            if in_string:
                if escape:
                    escape = False
                elif c == '\\':
                    escape = True
                elif c == '"':
                    in_string = False
            elif c == '"':
                in_string = True
            elif c in '[{':
                depth += 1
                if depth > 8:
                    raise ValueError('unreadable input')
            elif c in ']}':
                depth -= 1
        class Pairs(list):
            pass
        def reject_constant(value: str) -> None:
            raise ValueError('unreadable input')
        data = json.loads(text, object_pairs_hook=Pairs, parse_constant=reject_constant)
        if not isinstance(data, list) or isinstance(data, Pairs):
            raise ValueError('unreadable input')
        rows = []
        for item in data:
            if not isinstance(item, Pairs) or len(item) != 2 or {k for k, v in item} != {'field', 'value'}:
                raise ValueError('unreadable input')
            obj = dict(item)
            if not isinstance(obj['field'], str) or not isinstance(obj['value'], str) or '\0' in obj['field'] or '\0' in obj['value']:
                raise ValueError('unreadable input')
            rows.append((obj['field'], obj['value']))
    else:
        rows = []
        for line in text.replace('\r\n', '\n').split('\n'):
            if not line:
                continue
            if '=' not in line:
                raise ValueError('unreadable input')
            field, value = line.split('=', 1)
            if not field:
                raise ValueError('unreadable input')
            rows.append((field, value))
    if len(rows) > 10000:
        raise ValueError('unreadable input')
    parsed = [parse_quantity(value) for field, value in rows]
    groups = {}
    for (field, _), item in zip(rows, parsed):
        if 'error' not in item:
            groups.setdefault(field, []).append(item)
    mixed = {}
    for field, items in groups.items():
        # A BinarySI value below one byte is reported as DecimalSI. Keep the
        # binary family from the original suffix so that pair is still a mix.
        if any(x['suffix'] in BINARY for x in items) and any(x['suffix'] in ('k', 'M', 'G', 'T', 'P', 'E') or x['format'] == 'DecimalExponent' for x in items):
            suffixes = {x['suffix'] for x in items}
            mixed[field] = MESSAGES['unit-mix'] + ''.join('; ' + message for a, b, message in PAIRS if a in suffixes and b in suffixes)
    records = []
    for index, ((field, value), item) in enumerate(zip(rows, parsed), 1):
        record = {'index': index, 'field': field, 'value': value, 'ok': 'error' not in item, 'findings': []}
        findings = record['findings']
        if 'error' in item:
            findings.append(finding(item['error']))
            record['error'] = item['error']
        else:
            for flag in ('rounded', 'clamped'):
                if item[flag]:
                    findings.append(finding(flag))
            memory = 'memory' in field or 'storage' in field
            if memory and item['value'].denominator != 1:
                findings.append(finding('sub-byte'))
            if memory and item['suffix'] == 'm':
                findings.append(finding('millibyte'))
            if field in mixed:
                findings.append(finding('unit-mix', mixed[field]))
            number = item['value']
            record.update(exact=decimal_text(number), numerator=number.numerator, denominator=number.denominator, canonical=item['canonical'], format=item['format'])
        records.append(record)
    return {'finding_count': sum(len(r['findings']) for r in records), 'records': records}


def report_bytes(data: bytes) -> Dict[str, Any]:
    if b'\0' in data:
        raise ValueError('unreadable input')
    return analyze_text(data.decode('utf-8'))


def render_text(report: Dict[str, Any]) -> str:
    lines = []
    for r in report['records']:
        lines.extend(['record ' + str(r['index']), 'field ' + json.dumps(r['field']), 'value ' + json.dumps(r['value'])])
        if r['ok']:
            lines.extend(['exact ' + r['exact'], 'fraction ' + integer_text(r['numerator']) + '/' + integer_text(r['denominator']), 'canonical ' + json.dumps(r['canonical']), 'format ' + r['format']])
        else:
            lines.append('error ' + r['error'])
        lines.extend('finding ' + f['code'] + ' ' + f['message'] for f in r['findings'])
        lines.append('')
    lines.append('findings ' + str(report['finding_count']))
    return '\n'.join(lines) + '\n'
