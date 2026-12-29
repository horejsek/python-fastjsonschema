import os
import pytest
import shutil

from fastjsonschema import JsonSchemaValueException
from fastjsonschema import compile_to_code, compile as compile_spec


def test_compile_to_code(tmp_path, monkeypatch):
    code = compile_to_code({
        'properties': {
            'a': {'type': 'string'},
            'b': {'type': 'integer'},
            'c': {'format': 'hostname'},  # Test generation of regex patterns to the file.
        }
    })
    with open(tmp_path / 'schema_1.py', 'w') as f:
        f.write(code)
    with monkeypatch.context() as m:
        m.syspath_prepend(tmp_path)
        from schema_1 import validate
    assert validate({
        'a': 'a',
        'b': 1, 
        'c': 'example.com',
    }) == {
        'a': 'a',
        'b': 1,
        'c': 'example.com',
    }

def test_compile_to_code_ipv6_regex(tmp_path, monkeypatch):
    code = compile_to_code({
        'properties': {
            'ip': {'format': 'ipv6'},
        }
    })
    with open(tmp_path / 'schema_2.py', 'w') as f:
        f.write(code)
    with monkeypatch.context() as m:
        m.syspath_prepend(tmp_path)
        from schema_2 import validate
    assert validate({
        'ip': '2001:0db8:85a3:0000:0000:8a2e:0370:7334'
    }) == {
        'ip': '2001:0db8:85a3:0000:0000:8a2e:0370:7334'
    }

# https://github.com/horejsek/python-fastjsonschema/issues/74
def test_compile_complex_one_of_all_of():
    compile_spec({
        "oneOf": [
            {
                "required": [
                    "schema"
                ]
            },
            {
                "required": [
                    "content"
                ],
                "allOf": [
                    {
                        "not": {
                            "required": [
                                "style"
                            ]
                        }
                    },
                    {
                        "not": {
                            "required": [
                                "explode"
                            ]
                        }
                    }
                ]
            }
        ]
    })


def test_compile_to_code_custom_format(tmp_path, monkeypatch):
    formats = {'my-format': str.isidentifier}
    code = compile_to_code({'type': 'string', 'format': 'my-format'}, formats=formats)
    with open(tmp_path / 'schema_3.py', 'w') as f:
        f.write(code)
    with monkeypatch.context() as m:
        m.syspath_prepend(tmp_path)
        from schema_3 import validate
    assert validate("valid", formats) == "valid"
    with pytest.raises(JsonSchemaValueException) as exc:
        validate("not-valid", formats)
    assert exc.value.message == "data must be my-format"


def test_compile_to_code_custom_format_with_refs(tmp_path, monkeypatch):
    schema = {
        'type': 'object',
        'properties': {
            'a': {'$ref': '#/definitions/a'}
        },
        'definitions': {
            'a': {
                '$id': '#/definitions/a',
                'type': 'array',
                'items': {'type': 'string', 'format': 'my-format'}
            }
        }
    }
    formats = {'my-format': str.isidentifier}
    code = compile_to_code(schema, formats=formats)

    (tmp_path / "schema_4.py").write_text(code, encoding="utf-8")
    with monkeypatch.context() as m:
        m.syspath_prepend(tmp_path)
        from schema_4 import validate

    assert validate({"a": ["identifier"]}, formats) is not None
    with pytest.raises(JsonSchemaValueException) as exc:
        validate({"a": ["identifier", "not-valid"]}, formats)
    assert exc.value.message == "data.a[1] must be my-format"


def test_compile_to_code_regex_format_keeps_other_imports(tmp_path, monkeypatch):
    code = compile_to_code({
        'properties': {
            'pattern': {'type': 'string', 'format': 'regex'},
            'minimum': {'type': 'number'},
        }
    })

    (tmp_path / "schema_5.py").write_text(code, encoding="utf-8")
    with monkeypatch.context() as m:
        m.syspath_prepend(tmp_path)
        from schema_5 import validate

    assert validate({'pattern': '^a+$', 'minimum': 1.5}) == {'pattern': '^a+$', 'minimum': 1.5}
    with pytest.raises(JsonSchemaValueException) as exc:
        validate({'pattern': '(', 'minimum': 1.5})
    assert exc.value.message == "data.pattern must be a valid regex"
    with pytest.raises(JsonSchemaValueException) as exc:
        validate({'pattern': '^a+$', 'minimum': 'one'})
    assert exc.value.message == "data.minimum must be number"


def test_compile_to_code_unique_items(tmp_path, monkeypatch):
    code = compile_to_code({'type': 'array', 'uniqueItems': True})

    (tmp_path / "schema_6.py").write_text(code, encoding="utf-8")
    with monkeypatch.context() as m:
        m.syspath_prepend(tmp_path)
        from schema_6 import validate

    assert validate([1, 2, {'a': [3, 4]}]) == [1, 2, {'a': [3, 4]}]
    with pytest.raises(JsonSchemaValueException) as exc:
        validate([{'a': [1, 2]}, {'a': [1, 2]}])
    assert exc.value.rule == 'uniqueItems'

    deep_a, deep_b, deep_c = 1, 1, 2
    for _ in range(1000):
        deep_a = [deep_a]
        deep_b = [deep_b]
        deep_c = [deep_c]
    assert validate([deep_a, deep_c]) == [deep_a, deep_c]
    with pytest.raises(JsonSchemaValueException) as exc:
        validate([deep_a, deep_b])
    assert exc.value.rule == 'uniqueItems'
