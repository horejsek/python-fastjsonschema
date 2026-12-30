# pylint: disable=import-outside-toplevel

"""
JSON Schema URI resolution scopes and dereferencing

https://tools.ietf.org/id/draft-zyp-json-schema-04.html#rfc.section.7

Code adapted from https://github.com/Julian/jsonschema
"""

import contextlib
import json
import re
import sys
from collections.abc import Callable, Iterator, Mapping
from typing import Any
from urllib import parse as urlparse
from urllib.parse import unquote

from .exceptions import JsonSchemaDefinitionException

MAX_SCHEMA_WALK_DEPTH = min(500, sys.getrecursionlimit() // 2)
SUBSCHEMA_ARRAY_KEYWORDS = ('allOf', 'anyOf', 'oneOf', 'items')
SUBSCHEMA_MAP_KEYWORDS = ('properties', 'patternProperties', 'definitions', '$defs', 'dependencies', 'dependentSchemas')
SUBSCHEMA_KEYWORDS = (
    'additionalItems', 'additionalProperties', 'contains', 'contentSchema', 'else', 'if', 'items',
    'not', 'propertyNames', 'then', 'unevaluatedItems', 'unevaluatedProperties',
)


def get_id(schema: dict[str, Any]) -> str:
    """
    Originally ID was `id` and since v7 it's `$id`.
    """
    return schema.get('$id', schema.get('id', ''))


def _subschemas(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """
    Yield the subschemas of ``node``.

    Only the keywords that hold schemas are followed. The value of any other
    keyword is data, so an ``$id`` or a ``$ref`` in it is a plain property name
    and must not be resolved.
    """
    for key, item in node.items():
        if key in SUBSCHEMA_MAP_KEYWORDS and isinstance(item, dict):
            yield from (sub for sub in item.values() if isinstance(sub, dict))
        elif key in SUBSCHEMA_KEYWORDS and isinstance(item, dict):
            yield item
        elif key in SUBSCHEMA_ARRAY_KEYWORDS and isinstance(item, list):
            yield from (sub for sub in item if isinstance(sub, dict))


def resolve_path(schema: Any, fragment: str) -> Any:
    """
    Return definition from path.

    Path is unescaped according https://tools.ietf.org/html/rfc6901
    """
    fragment = fragment.lstrip('/')
    parts = unquote(fragment).split('/') if fragment else []
    for part in parts:
        part = part.replace('~1', '/').replace('~0', '~')
        if isinstance(schema, list):
            schema = schema[int(part)]
        elif part in schema:
            schema = schema[part]
        else:
            raise JsonSchemaDefinitionException('Unresolvable ref: {}'.format(part))
    return schema


def join_uri(base: str, ref: str) -> str:
    """Resolve a reference without dropping a non-hierarchical base for a fragment."""
    if ref.startswith('#'):
        return urlparse.urldefrag(base)[0] + ref
    return urlparse.urljoin(base, ref)


def normalize(uri: str) -> str:
    return urlparse.urlsplit(uri).geturl()


def resolve_remote(uri: str, handlers: Mapping[str, Callable[[str], Any]]) -> Any:
    """
    Resolve a remote ``uri`` through the handler registered for its scheme.

    Nothing is fetched implicitly. A scheme without a handler is refused, so a
    schema cannot make the library read a local file (``file:``) or open a
    network connection by itself, and a ``$ref`` cannot block the caller on an
    unresponsive host. Register the schemes you trust in ``handlers``.
    """
    scheme = urlparse.urlsplit(uri).scheme
    if scheme not in handlers:
        raise JsonSchemaDefinitionException(
            'No handler registered for the {!r} scheme of {!r}; pass one in '
            'handlers to resolve remote references.'.format(scheme, uri)
        )
    return handlers[scheme](uri)


class RefResolver:  # pylint: disable=too-many-instance-attributes
    """
    Resolve JSON References.
    """

    # pylint: disable=dangerous-default-value,too-many-arguments
    def __init__(
        self,
        base_uri: str,
        schema: dict[str, Any] | bool,
        store: dict[str, Any] | None = None,
        cache: bool = True,
        handlers: Mapping[str, Callable[[str], Any]] = {},
        ref_siblings: bool = False,
    ) -> None:
        """
        `base_uri` is URI of the referring document from the `schema`.
        `store` is an dictionary that will be used to cache the fetched schemas
        (if `cache=True`). A resolver gets a store of its own when none is
        given, so the schemas one resolver walked or fetched are not visible to
        another. Pass a `store` explicitly to share the cache between resolvers,
        or `cache=False` not to fill it.

        `ref_siblings` walks the schemas next to a `$ref` as well, which is needed
        since draft 2019-09, where keywords next to `$ref` apply too.
        """
        self.base_uri = base_uri
        self.resolution_scope = base_uri
        self.schema = schema
        self.store = {} if store is None else store
        self.cache = cache
        self.handlers = handlers
        self.ref_siblings = ref_siblings
        self._walked_uris: set[str] = set()
        self._scope_names: dict[str, str] = {}
        self.walk(schema)
        self._walked_uris.add(normalize(base_uri) if base_uri else '')

    @classmethod
    def from_schema(
        cls,
        schema: dict[str, Any] | bool,
        handlers: Mapping[str, Callable[[str], Any]] = {},
        **kwargs: Any,
    ) -> 'RefResolver':
        """
        Construct a resolver from a JSON schema object.
        """
        return cls(
            get_id(schema) if isinstance(schema, dict) else '',
            schema,
            handlers=handlers,
            **kwargs
        )

    @contextlib.contextmanager
    def in_scope(self, scope: str) -> Iterator[None]:
        """
        Context manager to handle current scope.
        """
        old_scope = self.resolution_scope
        self.resolution_scope = join_uri(old_scope, scope)
        try:
            yield
        finally:
            self.resolution_scope = old_scope

    @contextlib.contextmanager
    def resolving(self, ref: str) -> Iterator[Any]:
        """
        Context manager which resolves a JSON ``ref`` and enters the
        resolution scope of this ref.
        """
        new_uri = join_uri(self.resolution_scope, ref)
        uri, fragment = urlparse.urldefrag(new_uri)

        document_uri = uri or self.base_uri

        if uri and normalize(uri) in self.store:
            schema = self.store[normalize(uri)]
        elif not uri or uri == self.base_uri:
            schema = self.schema
        else:
            schema = resolve_remote(uri, self.handlers)
            if self.cache:
                self.store[normalize(uri)] = schema

        old_base_uri, old_schema = self.base_uri, self.schema
        self.base_uri, self.schema = document_uri, schema
        try:
            with self.in_scope(document_uri):
                self._ensure_walked(document_uri, schema)
                if fragment and not fragment.startswith('/'):
                    plain_name = normalize(join_uri(document_uri, '#' + fragment))
                    if plain_name in self.store:
                        yield self.store[plain_name]
                        return
                    raise JsonSchemaDefinitionException('Unresolvable ref: {}'.format(fragment))
                yield resolve_path(schema, fragment)
        finally:
            self.base_uri, self.schema = old_base_uri, old_schema

    def _ensure_walked(self, uri: str, schema: Any) -> None:
        normalized = normalize(uri) if uri else ''
        if normalized in self._walked_uris:
            return
        self.walk(schema, rewrite_refs=False)
        self._walked_uris.add(normalized)

    def _walk_ref_siblings(self, node: dict[str, Any], depth: int, rewrite_refs: bool) -> None:
        """
        Since draft 2019-09 keywords next to $ref apply too. They belong to the resource
        of an $id in the same node. Older drafts ignore everything next to $ref.
        """
        node_id = get_id(node)
        # A fragment-only $id does not change the base URI and must not replace the document.
        has_id = isinstance(node_id, str) and urlparse.urldefrag(node_id)[0] != ''
        with self.in_scope(node_id) if has_id else contextlib.nullcontext():
            if has_id:
                self.store[normalize(self.resolution_scope)] = node
            for item in _subschemas(node):
                self.walk(item, depth + 1, rewrite_refs)

    def get_uri(self) -> str:
        return normalize(self.resolution_scope)

    def get_scope_name(self) -> str:
        """
        Get current scope and return it as a valid function name.

        Every scope becomes one function in the generated module, so the name has
        to identify the scope on its own. Lower-casing and mapping everything
        outside ``[a-zA-Z0-9]`` to ``_`` lose information, so scopes that differ
        only in case or in punctuation are kept apart with a counter.
        """
        uri = self.get_uri()
        if uri in self._scope_names:
            return self._scope_names[uri]
        name = 'validate_' + unquote(self.resolution_scope).replace('~1', '_').replace('~0', '_').replace('"', '')
        name = re.sub(r'($[^a-zA-Z]|[^a-zA-Z0-9])', '_', name)
        name = name.lower().rstrip('_')
        taken = set(self._scope_names.values())
        if name in taken:
            counter = 2
            while '{}_{}'.format(name, counter) in taken:
                counter += 1
            name = '{}_{}'.format(name, counter)
        self._scope_names[uri] = name
        return name

    def walk(self, node: dict[str, Any] | bool, depth: int = 0, rewrite_refs: bool = True) -> None:
        """
        Walk thru schema and dereferencing ``id`` and ``$ref`` instances
        """
        if depth >= MAX_SCHEMA_WALK_DEPTH:
            raise JsonSchemaDefinitionException(
                'Schema is too deeply nested (maximum depth is {})'.format(MAX_SCHEMA_WALK_DEPTH)
            )

        if isinstance(node, bool):
            pass
        elif '$ref' in node and isinstance(node['$ref'], str):
            if rewrite_refs:
                ref = node['$ref']
                node['$ref'] = join_uri(self.resolution_scope, ref)
            if self.ref_siblings:
                self._walk_ref_siblings(node, depth, rewrite_refs)
        elif ('$id' in node or 'id' in node) and isinstance(get_id(node), str):
            with self.in_scope(get_id(node)):
                self.store[normalize(self.resolution_scope)] = node
                for item in _subschemas(node):
                    self.walk(item, depth + 1, rewrite_refs)
        else:
            for item in _subschemas(node):
                self.walk(item, depth + 1, rewrite_refs)
