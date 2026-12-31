import base64
import warnings

import pytest

from fastjsonschema import JsonSchemaValueException
from fastjsonschema import compile as compile_schema, compile_to_code


exc = JsonSchemaValueException('data must be string', value='{data}', name='data', definition='{definition}', rule='type')
@pytest.mark.parametrize('value, expected', [
    (0, exc),
    (None, exc),
    (True, exc),
    ('', ''),
    ('abc', 'abc'),
    ([], exc),
    ({}, exc),
])
def test_string(asserter, value, expected):
    asserter({'type': 'string'}, value, expected)


exc = JsonSchemaValueException('data must be shorter than or equal to 5 characters', value='{data}', name='data', definition='{definition}', rule='maxLength')
@pytest.mark.parametrize('value, expected', [
    ('', ''),
    ('qwer', 'qwer'),
    ('qwert', 'qwert'),
    ('qwertz', exc),
    ('qwertzuiop', exc),
])
def test_max_length(asserter, value, expected):
    asserter({
        'type': 'string',
        'maxLength': 5,
    }, value, expected)


exc = JsonSchemaValueException('data must be longer than or equal to 5 characters', value='{data}', name='data', definition='{definition}', rule='minLength')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('qwer', exc),
    ('qwert', 'qwert'),
    ('qwertz', 'qwertz'),
    ('qwertzuiop', 'qwertzuiop'),
])
def test_min_length(asserter, value, expected):
    asserter({
        'type': 'string',
        'minLength': 5,
    }, value, expected)


exc = JsonSchemaValueException('data must match pattern ^[ab]*[^ab]+(c{2}|d)$', value='{data}', name='data', definition='{definition}', rule='pattern')
@pytest.mark.parametrize('value, expected', [
    ('', exc),
    ('aacc', exc),
    ('aaccc', 'aaccc'),
    ('aacd', 'aacd'),
    ('aacd\n', exc),
])
def test_pattern(asserter, value, expected):
    asserter({
        'type': 'string',
        'pattern': '^[ab]*[^ab]+(c{2}|d)$',
    }, value, expected)


@pytest.mark.parametrize('pattern', [
    ' ',
    '\\x20',
])
def test_pattern_with_space(asserter, pattern):
    asserter({
        'type': 'string',
        'pattern': pattern,
    }, ' ', ' ')


def test_pattern_with_escape_no_warnings(asserter):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        asserter({
            'type': 'string',
            'pattern': '\\s'
        }, ' ', ' ')


@pytest.mark.parametrize('pattern', ['\x00', '[\x00-\x1f]'])
@pytest.mark.parametrize('detailed', [False, True])
@pytest.mark.parametrize('to_code', [False, True])
def test_pattern_with_null_character(pattern, detailed, to_code):
    schema = {'type': 'string', 'pattern': pattern}
    if to_code:
        namespace = {}
        exec(compile_to_code(schema, detailed_exceptions=detailed), namespace)
        validator = namespace['validate']
    else:
        validator = compile_schema(schema, detailed_exceptions=detailed)
    assert validator('\x00') == '\x00'
    with pytest.raises(JsonSchemaValueException) as exc_info:
        validator('x')
    assert exc_info.value.message == 'data must match pattern ' + pattern


exc = JsonSchemaValueException('data must be a valid regex', value='{data}', name='data', definition='{definition}', rule='format')
@pytest.mark.parametrize('value, expected', [
    ('[a-z]', '[a-z]'),
    ('[a-z', exc),
])
def test_regex_pattern(asserter, value, expected):
    asserter({
        'format': 'regex',
        'type': 'string'
    }, value, expected)


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('value', [
    'aGVsbG8=" onerror="alert(1)',
    'aGVs bG8=',
    '%%%%',
])
def test_content_encoding_base64_invalid_characters(schema_version, value):
    validator = compile_schema({'$schema': schema_version, 'contentEncoding': 'base64'})
    validator('aGVsbG8=')
    with pytest.raises(JsonSchemaValueException) as exc_info:
        validator(value)
    assert exc_info.value.message == 'data must be encoded by base64'


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('value', [
    'aGVsbG8=\n',
    'aGVsbG8=\r\n',
    # MIME-style base64 (RFC 2045) is wrapped at 76 characters.
    base64.encodebytes(bytes(range(100))).decode(),
])
def test_content_encoding_base64_line_breaks(schema_version, value):
    validator = compile_schema({'$schema': schema_version, 'contentEncoding': 'base64'})
    validator(value)


CONTENT_KEYWORDS = [
    ({'contentEncoding': 'base64'}, 'aGVsbG8='),
    ({'contentMediaType': 'application/json'}, '{"a": 1, "b": 2}'),
]


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('content_keyword, value', CONTENT_KEYWORDS)
def test_keywords_after_a_content_keyword_see_the_string(schema_version, content_keyword, value):
    validator = compile_schema({
        '$schema': schema_version,
        'allOf': [content_keyword, {'type': 'string', 'maxLength': 5}],
    })
    with pytest.raises(JsonSchemaValueException) as exc_info:
        validator(value)
    assert exc_info.value.rule == 'maxLength'


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('content_keyword, value', CONTENT_KEYWORDS)
def test_pattern_after_a_content_keyword_matches_the_string(schema_version, content_keyword, value):
    validator = compile_schema({
        '$schema': schema_version,
        'allOf': [content_keyword, {'pattern': '^.+$'}],
    })
    assert validator(value) == value


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('content_keyword, value', CONTENT_KEYWORDS)
def test_content_keywords_return_the_value_unchanged(schema_version, content_keyword, value):
    validator = compile_schema(dict(content_keyword, **{'$schema': schema_version}))
    assert validator(value) == value


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('value', [
    # json.loads() accepts these Python constants, but they are not JSON.
    'NaN',
    'Infinity',
    '-Infinity',
    '{"a": NaN}',
    '[Infinity]',
    b'NaN',
])
def test_content_media_type_json_rejects_python_constants(schema_version, value):
    validator = compile_schema({
        '$schema': schema_version,
        'contentMediaType': 'application/json',
    })
    with pytest.raises(JsonSchemaValueException) as exc_info:
        validator(value)
    assert exc_info.value.message == 'data must be valid JSON'


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
def test_content_media_type_json_rejects_base64_python_constant(schema_version):
    validator = compile_schema({
        '$schema': schema_version,
        'contentEncoding': 'base64',
        'contentMediaType': 'application/json',
    })
    assert validator(base64.b64encode(b'{"a": 1}').decode())
    with pytest.raises(JsonSchemaValueException) as exc_info:
        validator(base64.b64encode(b'{"a": NaN}').decode())
    assert exc_info.value.message == 'data must be valid JSON'


@pytest.mark.parametrize('schema_version', [
    'http://json-schema.org/draft-07/schema',
    'https://json-schema.org/draft/2019-09/schema',
])
@pytest.mark.parametrize('value', [
    '{"a": 1}',
    # The same words inside a string are ordinary JSON.
    '[1, 2.5, "NaN", "Infinity", null, true]',
    '"-Infinity"',
    # A JSON number that overflows float is still a JSON number.
    '1e999',
    b'{"a": 1}',
])
def test_content_media_type_json_accepts_json(schema_version, value):
    validator = compile_schema({
        '$schema': schema_version,
        'contentMediaType': 'application/json',
    })
    assert validator(value) == value
