from .draft04 import CONTROL_CHARS_REGEX, DATE_REGEX, URI_SCHEME_REGEX
from .draft06 import CodeGeneratorDraft06
from .generator import VALIDATION_EXCEPTIONS


# A label of an internationalized host name: same shape as in `hostname`, but a letter
# or digit may be any Unicode letter or digit ([^\W_]) and combining marks of common
# scripts are allowed after the first character. Punctuation, symbols and spaces (also
# fullwidth ones such as U+FF0F) are not. IDNA2008 context rules are not checked.
IDN_ALNUM_REGEX = r'[^\W_]'
IDN_MARK_REGEX = (
    # `(?![^\W_])`: a letter or digit can match only the first alternative, so
    # characters in the overlapping ranges below cannot cause backtracking.
    r'(?![^\W_])[\u0300-\u036f\u0483-\u0489\u0591-\u05c7\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed'
    r'\u0900-\u0dff\u0e00-\u0eff\u0f00-\u0fff\u1000-\u109f\u1780-\u17ff\u3099\u309a]'
)
IDN_LABEL_REGEX = (
    IDN_ALNUM_REGEX + r'(?:(?:' + IDN_ALNUM_REGEX + r'|' + IDN_MARK_REGEX + r'|-){0,61}'
    r'(?:' + IDN_ALNUM_REGEX + r'|' + IDN_MARK_REGEX + r'))?'
)


class CodeGeneratorDraft07(CodeGeneratorDraft06):
    FORMAT_REGEXS = dict(CodeGeneratorDraft06.FORMAT_REGEXS, **{
        'date': r'^(?:' + DATE_REGEX + r')\Z',
        'iri': r'^' + URI_SCHEME_REGEX + r':(\/?\/?)[^\s' + CONTROL_CHARS_REGEX + r']+\Z',
        'iri-reference': (
            r'^(\w+:(\/?\/?))?[^#\\\s' + CONTROL_CHARS_REGEX + r']*'
            r'(#[^\\\s' + CONTROL_CHARS_REGEX + r']*)?\Z'
        ),
        'idn-email': (
            r'^[^@' + CONTROL_CHARS_REGEX + r']+'
            r'@(?=[^@][^@.]*\.[^@])[^@' + CONTROL_CHARS_REGEX + r']+\Z'
        ),
        # pylint: disable=line-too-long
        'idn-hostname': r'^(?:' + IDN_LABEL_REGEX + r'\.)*' + IDN_LABEL_REGEX + r'\Z',
        'relative-json-pointer': r'^(?:0|[1-9][0-9]*)(?:#|(?:\/(?:[^~/]|~0|~1)*)*)\Z',
        #'regex': r'',
        'time': (
            r'^(?P<hour>[01]?[0-9]|2[0-3]):(?P<minute>[0-5]?[0-9])'
            r'(?::(?P<second>[0-5]?[0-9]|60)(?:\.(?P<microsecond>[0-9]+))?'
            r'([zZ]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?)?\Z'
        ),
    })

    def __init__(
        self,
        definition,
        resolver=None,
        formats={},
        use_default=True,
        use_formats=True,
        detailed_exceptions=True,
        fast_fail=True
    ):
        super().__init__(definition, resolver, formats, use_default, use_formats, detailed_exceptions, fast_fail)
        # pylint: disable=duplicate-code
        self._json_keywords_to_function.update((
            ('if', self.generate_if_then_else),
            ('contentEncoding', self.generate_content_encoding),
            ('contentMediaType', self.generate_content_media_type),
        ))

    def generate_if_then_else(self):
        """
        Implementation of if-then-else.

        .. code-block:: python

            {
                'if': {
                    'exclusiveMaximum': 0,
                },
                'then': {
                    'minimum': -10,
                },
                'else': {
                    'multipleOf': 2,
                },
            }

        Valid values are any between -10 and 0 or any multiplication of two.
        """
        with self.l('try:', optimize=False):
            code_len = len(self._code)
            # An else branch runs inside the except, where this error becomes its __context__.
            with self.trial_validation(discard_errors='else' not in self._definition):
                self.generate_func_code_block(
                    self._definition['if'],
                    self._variable,
                    self._variable_name,
                    clear_variables=True
                )
            if len(self._code) == code_len:
                self.l('pass')
        with self.l('except {}:', VALIDATION_EXCEPTIONS):
            if 'else' in self._definition:
                code_len = len(self._code)
                self.generate_func_code_block(
                    self._definition['else'],
                    self._variable,
                    self._variable_name,
                    clear_variables=True
                )
                if len(self._code) == code_len:
                    self.l('pass')
            else:
                self.l('pass')
        if 'then' in self._definition:
            with self.l('else:'):
                code_len = len(self._code)
                self.generate_func_code_block(
                    self._definition['then'],
                    self._variable,
                    self._variable_name,
                    clear_variables=True
                )
                if len(self._code) == code_len:
                    self.l('pass')

    def generate_content_encoding(self):
        """
        Means decoding value when it's encoded by base64.

        .. code-block:: python

            {
                'contentEncoding': 'base64',
            }

        The decoded bytes go to ``{variable}_content``, so that the keywords
        after this one keep seeing the string that is being validated.
        """
        if self._definition['contentEncoding'] == 'base64':
            with self.l('if isinstance({variable}, str):'):
                with self.l('try:'):
                    self.l('import base64')
                    self.l('{variable}_content = {variable}.replace("\\r", "").replace("\\n", "")')
                    self.l('{variable}_content = base64.b64decode({variable}_content, validate=True)')
                with self.l('except Exception:'):
                    self.exc('{name} must be encoded by base64')
                with self.l('if {variable}_content == "":'):
                    self.exc('contentEncoding must be base64')

    def generate_content_media_type(self):
        """
        Means loading value when it's specified as JSON.

        .. code-block:: python

            {
                'contentMediaType': 'application/json',
            }

        With ``contentEncoding`` the media type applies to what that keyword
        decoded, otherwise to the value itself.
        """
        if self._definition['contentMediaType'] == 'application/json':
            with self.l('if isinstance({variable}, (bytes, str)):'):
                if self._definition.get('contentEncoding') == 'base64':
                    # For a string, contentEncoding ran first and left its bytes in
                    # {variable}_content; a bytes value went past it untouched.
                    with self.l('if not isinstance({variable}, str):'):
                        self.l('{variable}_content = {variable}')
                else:
                    self.l('{variable}_content = {variable}')
                self._generate_json_content()

    def _generate_json_content(self):
        content = '{}_content'.format(self._variable)
        with self.l('if isinstance({content}, bytes):', content=content):
            with self.l('try:'):
                self.l('{content} = {content}.decode("utf-8")', content=content)
            with self.l('except Exception:'):
                self.exc('{name} must encoded by utf8')
        with self.l('if isinstance({content}, str):', content=content):
            with self.l('try:'):
                self.l('import json')
                # json.loads() also accepts the Python constants NaN, Infinity
                # and -Infinity, which are not JSON (RFC 8259). parse_constant
                # is called for exactly those three, so reject them there
                # instead of scanning the text, where the same words are fine
                # inside a string.
                with self.l('def _reject_json_constant(constant):'):
                    self.l('raise ValueError(constant)')
                self.l(
                    'json.loads({content}, parse_constant=_reject_json_constant)',
                    content=content,
                )
            with self.l('except Exception:'):
                self.exc('{name} must be valid JSON')
