import json
from pathlib import Path
import subprocess
import unittest
from fractions import Fraction

from k8s_quantity_check import analyze_text, report_bytes, parse_quantity, decimal_text


class QuantityTests(unittest.TestCase):
    def test_vector_table(self):
        errors = {'': 'format', '1x': 'format', '1Mib': 'format', '1ki': 'suffix', '1mi': 'suffix', '1K': 'suffix', 'e-10': 'numeric', '1e5000': 'numeric', 'A' * 4097: 'numeric'}
        for text, error in errors.items():
            with self.subTest(text=text[:20]):
                self.assertEqual(parse_quantity(text), {'error': error})
        vectors = '''
0|0|DecimalSI|0|0|0
-0|0|DecimalSI|0|0|0
+0|0|DecimalSI|0|0|0
00|0|DecimalSI|0|0|0
1|1|DecimalSI|1|0|0
1.5|1500m|DecimalSI|3/2|0|0
1.5Gi|1536Mi|BinarySI|1610612736|0|0
1.2345|1234500u|DecimalSI|2469/2000|0|0
0.9n|1n|DecimalSI|1/1000000000|1|0
1.1n|2n|DecimalSI|1/500000000|1|0
8Ei|9223372036854775807|BinarySI|9223372036854775807|0|1
-8Ei|-9223372036854775807|BinarySI|-9223372036854775807|0|1
7Ei|7Ei|BinarySI|8070450532247928832|0|0
0.1Gi|107374182400m|BinarySI|536870912/5|0|0
0.5Gi|512Mi|BinarySI|536870912|0|0
1Gi|1Gi|BinarySI|1073741824|0|0
128M|128M|DecimalSI|128000000|0|0
128Mi|128Mi|BinarySI|134217728|0|0
128m|128m|DecimalSI|16/125|0|0
100m|100m|DecimalSI|1/10|0|0
1.|1.|DecimalSI|1|0|0
+1|+1|DecimalSI|1|0|0
01|01|DecimalSI|1|0|0
1.G|1.G|DecimalSI|1000000000|0|0
1e3|1e3|DecimalExponent|1000|0|0
1000|1k|DecimalSI|1000|0|0
2.5Ki|2560|BinarySI|2560|0|0
1024Mi|1Gi|BinarySI|1073741824|0|0
18446744073709551616|18446744073709551616|DecimalSI|18446744073709551616|0|0
1e6|1e6|DecimalExponent|1000000|0|0
1k|1k|DecimalSI|1000|0|0
1Ki|1Ki|BinarySI|1024|0|0
1G|1G|DecimalSI|1000000000|0|0
1T|1T|DecimalSI|1000000000000|0|0
1P|1P|DecimalSI|1000000000000000|0|0
1E|1E|DecimalSI|1000000000000000000|0|0
5.4|5400m|DecimalSI|27/5|0|0
0.125|125m|DecimalSI|1/8|0|0
0.001|1m|DecimalSI|1/1000|0|0
1.953125Ki|2000|BinarySI|2000|0|0
1500m|1500m|DecimalSI|3/2|0|0
1536Mi|1536Mi|BinarySI|1610612736|0|0
-1.5|-1500m|DecimalSI|-3/2|0|0
0.0000000001|1n|DecimalSI|1/1000000000|1|0
1.234567890123456789012345678901|1234567891n|DecimalSI|1234567891/1000000000|1|0
'''
        for line in vectors.strip().splitlines():
            text, canonical, fmt, value, rounded, clamped = line.split('|')
            with self.subTest(text=text):
                result = parse_quantity(text)
                self.assertEqual((result['canonical'], result['format'], result['value'], result['rounded'], result['clamped']), (canonical, fmt, Fraction(value), bool(int(rounded)), bool(int(clamped))))

    def codes(self, text):
        return [[f['code'] for f in r['findings']] for r in analyze_text(text)['records']]

    def test_sub_byte_on_memory(self): self.assertEqual(self.codes('memory=0.1Gi'), [['sub-byte']])
    def test_sub_byte_skipped_for_whole_byte(self): self.assertEqual(self.codes('memory=1Gi\nmemory=0.5Gi'), [[], []])
    def test_sub_byte_on_storage(self): self.assertEqual(self.codes('ephemeral-storage=0.1Gi'), [['sub-byte']])
    def test_sub_byte_skipped_for_cpu(self): self.assertEqual(self.codes('cpu=0.1Gi'), [[]])
    def test_case_sensitive_field(self): self.assertEqual(self.codes('Memory=0.1Gi'), [[]])
    def test_millibyte_on_memory(self): self.assertEqual(self.codes('memory=1000m'), [['millibyte']])
    def test_millibyte_skipped_for_cpu(self): self.assertEqual(self.codes('cpu=100m'), [[]])
    def test_millibyte_and_sub_byte(self): self.assertEqual(self.codes('memory=128m'), [['sub-byte', 'millibyte']])
    def mix(self, a, b, clause):
        records = analyze_text('memory=1' + a + '\nmemory=1' + b)['records']
        for record in records:
            self.assertEqual(record['findings'][-1]['message'], 'decimal and binary suffixes on one field' + clause)
    def test_unit_mix_m_mi(self): self.mix('M', 'Mi', '; M is 4.6326% smaller than Mi')
    def test_unit_mix_after_sub_byte_normalization(self):
        records = analyze_text('memory=0.0000001Mi\nmemory=1M')['records']
        self.assertEqual(records[0]['format'], 'DecimalSI')
        message = 'decimal and binary suffixes on one field; M is 4.6326% smaller than Mi'
        for record in records:
            self.assertIn(message, [item['message'] for item in record['findings']])
    def test_unit_mix_g_gi(self): self.mix('G', 'Gi', '; G is 6.8677% smaller than Gi')
    def test_unit_mix_k_ki(self): self.mix('k', 'Ki', '; k is 1000 and Ki is 1024')
    def test_unit_mix_t_p_e(self):
        for a, b, c in [('T', 'Ti', '9.0505'), ('P', 'Pi', '11.1822'), ('E', 'Ei', '13.2638')]: self.mix(a, b, '; ' + a + ' is ' + c + '% smaller than ' + b)
    def test_unit_mix_exponent(self): self.mix('e6', 'Mi', '')
    def test_unit_mix_absent_same_family(self): self.assertEqual(self.codes('memory=1Mi\nmemory=2Mi'), [[], []])
    def test_unit_mix_absent_across_fields(self): self.assertEqual(self.codes('memory=128M\ndisk=128Mi'), [[], []])
    def test_unit_mix_on_every_ok_row(self):
        text = Path('samples/traps.txt').read_text()
        records = analyze_text(text)['records']
        self.assertEqual(self.codes(text), [['sub-byte', 'unit-mix'], ['unit-mix'], ['unit-mix'], ['sub-byte', 'millibyte', 'unit-mix'], ['suffix']])
        shared = 'decimal and binary suffixes on one field; M is 4.6326% smaller than Mi'
        memory_messages = []
        for record in records[:4]:
            messages = [item['message'] for item in record['findings'] if item['code'] == 'unit-mix']
            self.assertEqual(messages, [shared])
            memory_messages.append(messages[0])
        self.assertEqual(len(set(memory_messages)), 1)
        self.assertEqual(records[4]['value'], '1ki')
        self.assertFalse(any(item['code'] == 'unit-mix' for item in records[4]['findings']))
    def test_rounded_and_clamped_flags(self): self.assertEqual(self.codes('x=0.9n\nx=8Ei\nx=1.2345'), [['rounded'], ['clamped'], []])
    def test_fast_path_spelling(self):
        for value in ['1.', '+1', '01', '1.G', '1e3', '+2', '02', '+1k', '8Ki']:
            self.assertEqual(parse_quantity(value)['canonical'], value)
        self.assertEqual(parse_quantity('1000')['canonical'], '1k')
        for value, canonical, fmt in [
            ('0.0001Ki', '102400u', 'DecimalSI'),
            ('+10E', '10E', 'DecimalSI'),
            ('-10E', '-10E', 'DecimalSI'),
        ]:
            with self.subTest(value=value):
                result = parse_quantity(value)
                self.assertEqual((result['canonical'], result['format']), (canonical, fmt))
    def run_cli(self, *args, module='k8s_quantity_check'):
        return subprocess.run(['python3', '-B', '-m', module, *args], capture_output=True, text=True)
    def test_text_clean_bytes(self):
        result = self.run_cli('samples/clean.txt')
        self.assertEqual((result.returncode, result.stderr, result.stdout), (0, '', CLEAN_TEXT))
    def test_text_traps_bytes(self):
        result = self.run_cli('samples/traps.txt')
        self.assertEqual((result.returncode, result.stderr, result.stdout), (1, '', TRAPS_TEXT))
    def test_json_clean(self):
        result = self.run_cli('samples/clean.txt', '--json')
        self.assertEqual((result.returncode, result.stdout), (0, CLEAN_JSON))
    def test_json_flag_before_path(self): self.assertEqual(self.run_cli('--json', 'samples/clean.txt').stdout, self.run_cli('samples/clean.txt', '--json').stdout)
    def test_exit_2_missing(self):
        result = self.run_cli('samples/missing.txt')
        self.assertEqual((result.returncode, result.stdout, result.stderr), (2, '', 'k8s-quantity-check: unreadable input\n'))
    def bad(self, text):
        with self.assertRaises((ValueError, UnicodeError)): report_bytes(text.encode())
    def test_exit_2_line(self): self.bad('memory')
    def test_exit_2_extra_key(self): self.bad('[{"field":"a","value":"1","x":""}]')
    def test_exit_2_duplicate_key(self): self.bad('[{"field":"a","field":"b","value":"1"}]')
    def test_exit_2_non_string(self): self.bad('[{"field":"a","value":1}]')
    def test_exit_2_nan(self): self.bad('[{"field":"a","value":NaN}]')
    def test_exit_2_depth(self): self.bad('[' * 9 + ']' * 9)
    def test_empty_line_skipped(self): self.assertEqual(len(analyze_text('\nx=1\n\n')['records']), 1)
    def test_no_trim(self):
        record = analyze_text('memory =0.1Gi')['records'][0]
        self.assertEqual(record['field'], 'memory ')
        self.assertEqual([f['code'] for f in record['findings']], ['sub-byte'])
    def test_crlf_matches_lf(self): self.assertEqual(analyze_text('x=1\ny=2\n'), analyze_text('x=1\r\ny=2\r\n'))
    def test_usage_newline_escaped(self):
        result = self.run_cli('--bad\nx')
        self.assertEqual(result.returncode, 2)
        self.assertIn('\\n', result.stderr)
        self.assertEqual(result.stderr.count('\n'), 1)
    def test_help_two_columns(self):
        # Pass only the desired column setting; do not inspect the process environment.
        a = subprocess.run(['python3', '-B', '-m', 'k8s_quantity_check', '--help'], capture_output=True, text=True, env={'COLUMNS': '40'})
        b = subprocess.run(['python3', '-B', '-m', 'k8s_quantity_check', '--help'], capture_output=True, text=True, env={'COLUMNS': '80'})
        self.assertEqual((a.returncode, b.returncode, ' '.join(a.stdout.split())), (0, 0, ' '.join(b.stdout.split())))
    def test_both_modules(self): self.assertEqual(self.run_cli('samples/clean.txt').stdout, self.run_cli('samples/clean.txt', module='k8s_quantity_check.cli').stdout)
    def test_no_temp_files(self):
        source = Path(__file__).read_text()
        self.assertNotIn('temp' + 'file', source)
        self.assertNotIn('Named' + 'TemporaryFile', source)
    def test_negative_rounds_away(self): self.assertEqual((parse_quantity('-0.9n')['canonical'], parse_quantity('-0.9n')['rounded']), ('-1n', True))
    def test_non_ascii_digit_is_format(self):
        for value in ['\u0661', '1\u0660']: self.assertEqual(parse_quantity(value), {'error': 'format'})
    def test_infinity_exits_2(self): self.bad('[{"field":"a","value":Infinity}]')
    def test_missing_key_exits_2(self): self.bad('[{"field":"a"}]')
    def test_record_limit(self):
        self.assertEqual(len(analyze_text('x=1\n' * 10000)['records']), 10000)
        self.bad('x=1\n' * 10001)
    def test_bad_utf8_and_nul(self):
        for data in [b'\xff', b'x=1\0']:
            with self.assertRaises((ValueError, UnicodeError)): report_bytes(data)
        with self.assertRaises(ValueError): analyze_text('x=1\0')
        self.bad('[{"field":"a","value":"\\u0000"}]')
    def test_zero_millibyte(self): self.assertEqual(self.codes('memory=0m'), [['millibyte']])
    def test_small_suffix_not_unit_mix(self): self.assertEqual(self.codes('memory=1n\nmemory=1Mi'), [['sub-byte'], []])
    def test_exact_decimal_shape(self):
        self.assertEqual([decimal_text(Fraction(x)) for x in ['3/2', '1/10', '10']], ['1.5', '0.1', '10'])
        # The maximum input and exponent can produce more than 4300 digits.
        from k8s_quantity_check import render_json, render_text
        report = analyze_text('x=' + '9' * 4090 + 'e4096')
        record = report['records'][0]
        self.assertTrue(record['exact'].startswith('1' + '0' * 28))
        self.assertEqual(len(record['exact']), 8187)
        self.assertIn('fraction ' + record['exact'] + '/1', render_text(report))
        self.assertIn('"numerator": ' + record['exact'], render_json(report))
        probe = subprocess.run(['python3', '-B', '-c',
            'import sys; get = getattr(sys, "get_int_max_str_digits", lambda: None); before = get(); import k8s_quantity_check; assert get() == before'], capture_output=True, text=True)
        self.assertEqual(probe.returncode, 0, probe.stderr)


CLEAN_TEXT = 'record 1\nfield "cpu"\nvalue "1"\nexact 1\nfraction 1/1\ncanonical "1"\nformat DecimalSI\n\nrecord 2\nfield "cpu"\nvalue "100m"\nexact 0.1\nfraction 1/10\ncanonical "100m"\nformat DecimalSI\n\nrecord 3\nfield "memory"\nvalue "128Mi"\nexact 134217728\nfraction 134217728/1\ncanonical "128Mi"\nformat BinarySI\n\nrecord 4\nfield "memory"\nvalue "1Gi"\nexact 1073741824\nfraction 1073741824/1\ncanonical "1Gi"\nformat BinarySI\n\nfindings 0\n'

TRAPS_TEXT = 'record 1\nfield "memory"\nvalue "0.1Gi"\nexact 107374182.4\nfraction 536870912/5\ncanonical "107374182400m"\nformat BinarySI\nfinding sub-byte not a whole number of bytes; write Mi or M\nfinding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi\n\nrecord 2\nfield "memory"\nvalue "128M"\nexact 128000000\nfraction 128000000/1\ncanonical "128M"\nformat DecimalSI\nfinding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi\n\nrecord 3\nfield "memory"\nvalue "128Mi"\nexact 134217728\nfraction 134217728/1\ncanonical "128Mi"\nformat BinarySI\nfinding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi\n\nrecord 4\nfield "memory"\nvalue "128m"\nexact 0.128\nfraction 16/125\ncanonical "128m"\nformat DecimalSI\nfinding sub-byte not a whole number of bytes; write Mi or M\nfinding millibyte suffix m means millibytes; write Mi or M\nfinding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi\n\nrecord 5\nfield "cpu"\nvalue "1ki"\nerror suffix\nfinding suffix quantity suffix is not allowed\n\nfindings 8\n'

CLEAN_JSON = '{\n  "finding_count": 0,\n  "records": [\n    {\n      "index": 1,\n      "field": "cpu",\n      "value": "1",\n      "ok": true,\n      "findings": [],\n      "exact": "1",\n      "numerator": 1,\n      "denominator": 1,\n      "canonical": "1",\n      "format": "DecimalSI"\n    },\n    {\n      "index": 2,\n      "field": "cpu",\n      "value": "100m",\n      "ok": true,\n      "findings": [],\n      "exact": "0.1",\n      "numerator": 1,\n      "denominator": 10,\n      "canonical": "100m",\n      "format": "DecimalSI"\n    },\n    {\n      "index": 3,\n      "field": "memory",\n      "value": "128Mi",\n      "ok": true,\n      "findings": [],\n      "exact": "134217728",\n      "numerator": 134217728,\n      "denominator": 1,\n      "canonical": "128Mi",\n      "format": "BinarySI"\n    },\n    {\n      "index": 4,\n      "field": "memory",\n      "value": "1Gi",\n      "ok": true,\n      "findings": [],\n      "exact": "1073741824",\n      "numerator": 1073741824,\n      "denominator": 1,\n      "canonical": "1Gi",\n      "format": "BinarySI"\n    }\n  ]\n}\n'
