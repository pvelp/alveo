"""Adapters for canonical specification providers."""

from ._inspection import AlternateProviderError as AlternateProviderError
from .alternate import AlternateProviderContext as AlternateProviderContext
from .alternate import read_alternate_context as read_alternate_context
from .speckit import SpecKitCapabilities as SpecKitCapabilities
from .speckit import read_speckit_capabilities as read_speckit_capabilities
