import datetime
import re
import time

import pytest

from fastjsonschema import JsonSchemaValueException, compile


exc = JsonSchemaValueException('data must be date-time', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('2018-02-05T14:17:10.00', exc),
    ('2018-02-05T14:17:10.00Z\n', exc),
    ('2018-02-05T14:17:10.00Z', '2018-02-05T14:17:10.00Z'),
    ('2018-02-05T14:17:10Z', '2018-02-05T14:17:10Z'),
    ('2020-09-09T01:01:01+0100', '2020-09-09T01:01:01+0100'),
    ('1998-12-31T23:59:60Z', '1998-12-31T23:59:60Z'),
    ('1990-12-31T15:59:60-08:00', '1990-12-31T15:59:60-08:00'),
    ('2020-00-10T01:01:01Z', exc),
    ('2020-13-10T01:01:01Z', exc),
    ('2020-19-10T01:01:01Z', exc),
    ('2020-01-00T01:01:01Z', exc),
    ('2020-01-32T01:01:01Z', exc),
    ('2020-01-39T01:01:01Z', exc),
    ('2020-01-01T24:00:00Z', exc),
    ('2020-01-01T29:00:00Z', exc),
    ('2020-01-01T01:01:61Z', exc),
    ('2020-01-01T01:01:01+24:00', exc),
    ('2020-01-01T01:01:01+01:60', exc),
    ('2020-02-30T01:01:01Z', exc),
    ('2021-02-29T01:01:01Z', exc),
    ('2021-04-31T01:01:01Z', exc),
    ('1963-06-1\u09eaT00:00:00Z', exc),
    ('1963-06-11T0\u09ea:00:00Z', exc),
    ('2020-01-01T00:00:00.\u0661\u0662Z', exc),
    ('2020-02-29T01:01:01Z', '2020-02-29T01:01:01Z'),
    ('2021-04-30T01:01:01Z', '2021-04-30T01:01:01Z'),
])
def test_datetime(asserter, value, expected):
    asserter({'type': 'string', 'format': 'date-time'}, value, expected)


exc = JsonSchemaValueException('data must be email', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('.john@example.com', exc),
    ('john.@example.com', exc),
    ('jo..hn@example.com', exc),
    ('jo..\nhn@example.com', exc),
    ('john@example', exc),
    ('john@.example', exc),
    ('john@example.', exc),
    ('john@exa@mple.com', exc),
    ('a@' + 'a.' * 1000 + '@', exc),
    ('john\r\nBcc: attacker@example.com', exc),
    ('john@example.com\nX-Injected: 1', exc),
    ('john@exa\x00mple.com', exc),
    ('john@example.com\x7f', exc),
    ('john\tdoe@example.com', exc),
    ('john@example.com', 'john@example.com'),
    ('john.doe@example.com', 'john.doe@example.com'),
    ('john@.example.com', 'john@.example.com'),
])
def test_email(asserter, value, expected):
    asserter({'type': 'string', 'format': 'email'}, value, expected)


exc = JsonSchemaValueException('data must be idn-email', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('john@example', exc),
    ('john@.example', exc),
    ('john@example.', exc),
    ('john@exa@mple.com', exc),
    ('a@a' + '.' * 1000 + '@', exc),
    ('john\r\nBcc: attacker@example.com', exc),
    ('john@example.com\nX-Injected: 1', exc),
    ('john@exa\x00mple.com', exc),
    ('john@example.com\x7f', exc),
    ('jöhn@exämple.com', 'jöhn@exämple.com'),
    ('john@.example.com', 'john@.example.com'),
])
def test_idn_email(asserter, value, expected):
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        'format': 'idn-email',
    }, value, expected)


exc = JsonSchemaValueException('data must be idn-hostname', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('-example.com', exc),
    ('example-.com', exc),
    ('ex_ample.com', exc),
    ('example..com', exc),
    ('example.com\n', exc),
    ('exa mple.com', exc),
    ('a' * 64 + '.com', exc),
    ('evil\uff0ecom', exc),
    ('example.com\uff0fpath', exc),
    ('user\uff20example.com', exc),
    ('\u0301example.com', exc),
    ('localhost', 'localhost'),
    ('example.com', 'example.com'),
    ('www.example.co.uk', 'www.example.co.uk'),
    ('xn--mnchen-3ya.de', 'xn--mnchen-3ya.de'),
    ('münchen.de', 'münchen.de'),
    ('실례.테스트', '실례.테스트'),
    ('例え.テスト', '例え.テスト'),
    ('हिन्दी.भारत', 'हिन्दी.भारत'),
    ('ภาษาไทย.ไทย', 'ภาษาไทย.ไทย'),
    ('a' * 63 + '.com', 'a' * 63 + '.com'),
    ('\u0915' * 40 + '!', exc),
])
def test_idn_hostname(asserter, value, expected):
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        'format': 'idn-hostname',
    }, value, expected)


@pytest.mark.parametrize('format_, value', [
    ('email', 'a@' + 'a.' * 25000 + '@'),
    ('idn-email', 'a@a' + '.' * 50000 + '@'),
    ('idn-hostname', 'ü' + '-' * 50000),
])
def test_email_long_input_is_rejected_quickly(format_, value):
    validator = compile({'$schema': 'http://json-schema.org/draft-07/schema', 'format': format_})
    start = time.perf_counter()
    with pytest.raises(JsonSchemaValueException):
        validator(value)
    assert time.perf_counter() - start < 1


exc = JsonSchemaValueException('data must be hostname', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('LDhsjf878&d', exc),
    ('bla.bla-', exc),
    ('example.example.com-', exc),
    ('example.example.com\n', exc),
    ('localhost', 'localhost'),
    ('example.com', 'example.com'),
    ('example.de', 'example.de'),
    ('example.fr', 'example.fr'),
    ('example.example.com', 'example.example.com'),
])
def test_hostname(asserter, value, expected):
    asserter({'type': 'string', 'format': 'hostname'}, value, expected)


exc = JsonSchemaValueException('data must be time', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('12:00:00', '12:00:00'),
    ('12:00:00Z', '12:00:00Z'),
    ('00:00:00.5+01:30', '00:00:00.5+01:30'),
    ('23:59:59-23:59', '23:59:59-23:59'),
    ('23:59:60Z', '23:59:60Z'),
    ('24:00:00Z', exc),
    ('29:00:00Z', exc),
    ('99:99:99', exc),
    ('12:60:00Z', exc),
    ('12:00:61Z', exc),
    ('12:00:00+24:00', exc),
    ('12:00:00+00:60', exc),
    ('1\u09e8:00:00Z', exc),
    ('12:00:00.\u0661Z', exc),
    ('08:30:15.Z', exc),
    ('08:30:15.1234567+09:00', '08:30:15.1234567+09:00'),
    ('08:30:15.123456789Z', '08:30:15.123456789Z'),
    ('08:30:15.123456789012Z', '08:30:15.123456789012Z'),
])
def test_time(asserter, value, expected):
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        'format': 'time',
    }, value, expected)


@pytest.mark.parametrize('draft, format_', [('04', 'uri'), ('07', 'iri')])
@pytest.mark.parametrize('value, valid', [
    ('git+ssh://example.org/repo', True),
    ('chrome-extension://example/path', True),
    ('org.example.app:/callback', True),
    ('H2:resource', True),
    ('1abc:resource', False),
    ('my_app:resource', False),
    ('éxample:resource', False),
])
def test_uri_and_iri_scheme(asserter, draft, format_, value, valid):
    expected = value if valid else JsonSchemaValueException(
        'data must be ' + format_, value='{data}', name='data', definition='{definition}', rule='format',
    )
    asserter({
        '$schema': 'http://json-schema.org/draft-{}/schema'.format(draft),
        'format': format_,
    }, value, expected)


@pytest.mark.parametrize('format_', ['uri', 'iri', 'uri-reference', 'iri-reference'])
@pytest.mark.parametrize('value, valid', [
    ('http://example.com/a?b=c#d', True),
    ('http://example.com/a\x00b', False),
    ('http://example.com/a\x1bb', False),
    ('http://example.com/a\x7fb', False),
    ('http://example.com/a#b\x00c', False),
])
def test_uri_and_iri_control_characters(asserter, format_, value, valid):
    expected = value if valid else JsonSchemaValueException(
        'data must be ' + format_, value='{data}', name='data', definition='{definition}', rule='format',
    )
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        'format': format_,
    }, value, expected)


exc = JsonSchemaValueException('data must be uri-template', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', ''),
    ('http://example.com/{term}', 'http://example.com/{term}'),
    ('http://example.com/{userId}', 'http://example.com/{userId}'),
    ('{?Query,lang}', '{?Query,lang}'),
    ('{user.name}', '{user.name}'),
    ('{.a.b,c:3}', '{.a.b,c:3}'),
    ('http://example.com/%2F{%2Fa}', 'http://example.com/%2F{%2Fa}'),
    ('{}', exc),
    ('{term', exc),
    ('{a.}', exc),
    ('{a..b}', exc),
    ('{.a.}', exc),
    ('{a:0}', exc),
    ('{a b}', exc),
    ('%2G', exc),
    # RFC 6570 erratum 6937 puts the apostrophe back into the literal set
    ("a'b", "a'b"),
    ("'{var}'", "'{var}'"),
    ('a\x7fb', exc),
])
def test_uri_template(asserter, value, expected):
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        'format': 'uri-template',
    }, value, expected)


exc = JsonSchemaValueException('data must be date', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('2018-2-5', exc),
    ('2018-02-05', '2018-02-05'),
    ('2018-10-31', '2018-10-31'),
    ('2018-02-29', exc),
    ('2018-02-30', exc),
    ('2018-04-31', exc),
    ('2018-06-31', exc),
    ('2018-09-31', exc),
    ('2018-11-31', exc),
    ('1900-02-29', exc),
    ('2100-02-29', exc),
    ('1963-06-1\u09ea', exc),
    ('\uff12\uff10\uff11\uff18-02-05', exc),
    ('2020-02-29', '2020-02-29'),
    ('2000-02-29', '2000-02-29'),
    ('2400-02-29', '2400-02-29'),
    ('2018-02-28', '2018-02-28'),
    ('2018-04-30', '2018-04-30'),
    ('2018-12-31', '2018-12-31'),
])
def test_date(asserter, value, expected):
    asserter({
        '$schema': 'http://json-schema.org/draft-07/schema',
        'format': 'date',
    }, value, expected)


exc = JsonSchemaValueException('data must be duration', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('P', exc),
    ('PT', exc),
    ('P1YT', exc),
    ('P1', exc),
    ('1Y', exc),
    ('P1D2M', exc),
    ('P1W1D', exc),
    # RFC 3339 Appendix A: a component may only be followed by the next one.
    ('P1Y2D', exc),
    ('PT1H2S', exc),
    ('P1Y2DT1H', exc),
    ('P1YT1H2S', exc),
    ('P4W', 'P4W'),
    ('P1Y', 'P1Y'),
    ('P1M', 'P1M'),
    ('P1D', 'P1D'),
    ('P1Y2M', 'P1Y2M'),
    ('P2M3D', 'P2M3D'),
    ('P1Y2M3D', 'P1Y2M3D'),
    ('PT1H', 'PT1H'),
    ('PT1M', 'PT1M'),
    ('PT1S', 'PT1S'),
    ('PT1H2M', 'PT1H2M'),
    ('PT2M3S', 'PT2M3S'),
    ('PT1H2M3S', 'PT1H2M3S'),
    ('P1DT1S', 'P1DT1S'),
    ('P1Y2M3DT4H5M6S', 'P1Y2M3DT4H5M6S'),
])
def test_duration(asserter, value, expected):
    asserter({
        '$schema': 'https://json-schema.org/draft/2019-09/schema',
        'type': 'string',
        'format': 'duration',
    }, value, expected)


exc = JsonSchemaValueException('data must be ipv4', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('03.04.05', exc),
    ('2001:db8::1:1', exc),
    ('::ffff:1.1.1.1', exc),
    # Leading zeros must be rejected (octal interpretation, CVE-2021-28918).
    ('01.2.3.4', exc),
    ('1.2.3.04', exc),
    ('00.1.2.3', exc),
    ('1.1.1.1', '1.1.1.1'),
    ('192.168.0.1', '192.168.0.1'),
])
def test_ipv4(asserter, value, expected):
    asserter({'type': 'string', 'format': 'ipv4'}, value, expected)


exc = JsonSchemaValueException('data must be ipv6', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('bla', exc),
    ('1.1.1.1', exc),
    ('2001:db8::1:1', '2001:db8::1:1'),
    ('::ffff:1.1.1.1', '::ffff:1.1.1.1'),
    # One group before '::', the rest after it.
    ('1::2:3:4:5:6', '1::2:3:4:5:6'),
    ('1::2:3:4:1.2.3.4', '1::2:3:4:1.2.3.4'),
    ('1::2:3:4:5:6:7:8', exc),
])
def test_ipv6(asserter, value, expected):
    asserter({'type': 'string', 'format': 'ipv6'}, value, expected)


exc = JsonSchemaValueException('data must be custom-format', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value,expected,custom_format', [
    ('', exc, r'^[ab]$'),
    ('', exc, lambda value: value in ('a', 'b')),
    ('a', 'a', r'^[ab]$'),
    ('a', 'a', lambda value: value in ('a', 'b')),
    ('c', exc, r'^[ab]$'),
    ('c', exc, lambda value: value in ('a', 'b')),
])
def test_custom_format(asserter, value, expected, custom_format):
    asserter({'format': 'custom-format'}, value, expected, formats={
        'custom-format': custom_format,
    })


@pytest.mark.parametrize('custom_format,value,expected', [
    (r'[ab]+', 'ab', 'ab'),
    (r'[ab]+', 'abc', exc),
    (r'[ab]+', 'ab\n', exc),
    (r'[ab]+', 'xab', exc),
    (r'foo|bar', 'bar', 'bar'),
    (r'foo|bar', 'foobar', exc),
    (r'^[ab]$', 'a', 'a'),
    (r'^[ab]$', 'a\n', exc),
])
def test_custom_format_matches_whole_value(asserter, custom_format, value, expected):
    asserter({'format': 'custom-format'}, value, expected, formats={
        'custom-format': custom_format,
    })


def test_custom_format_override(asserter):
    asserter({'format': 'date-time'}, 'a', 'a', formats={
        'date-time': r'^[ab]$',
    })


def test_disable_formats(asserter):
    asserter({'format': 'date-time'}, 'bla', 'bla', use_formats=False)

