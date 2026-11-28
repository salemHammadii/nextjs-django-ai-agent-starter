"""Shared serializers: contracts exposed by the OpenAPI schema.

`EnvelopeSerializer` mirrors `EnvelopePagination.get_paginated_response_schema`
(`apps.core.pagination`) for the rare cases where drf-spectacular cannot wrap
automatically (polymorphic answers).
"""
from rest_framework import serializers


class EnvelopeSerializer(serializers.Serializer):
    """Paginated envelope base: subclass it to type `results`."""

    count = serializers.IntegerField()
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    results = serializers.ListField()
