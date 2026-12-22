"""Inspect Agent Skills progressively without evaluating or executing their contents."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from unicodedata import normalize
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

from alveo.bootstrap.discovery import _directory
from alveo.domain.skills import SkillMetadata

from ._local import (
    MANIFEST_LIMIT,
    RegistryError,
    decode_definition,
    open_registry_file,
    open_registry_root,
    read_bounded,
    resource_path,
)

_METADATA_LIMIT = 64 * 1024
_RESOURCE_LIMIT = 2 * 1024 * 1024
_SKILL_FILE = PurePosixPath("SKILL.md")


@dataclass(frozen=True)
class DiscoveredSkill:
    directory: str
    metadata: SkillMetadata
    frontmatter_sha256: str


def _discover_header(stream: BinaryIO, name: str) -> DiscoveredSkill:
    line = stream.readline(_METADATA_LIMIT + 1)
    if line.removeprefix(b"\xef\xbb\xbf").rstrip(b"\r\n") != b"---":
        raise RegistryError("SKILL.md must start with a YAML frontmatter delimiter.")

    digest = hashlib.sha256(line)
    remaining = _METADATA_LIMIT - len(line)
    header = bytearray()
    while remaining > 0:
        line = stream.readline(remaining + 1)
        if not line or len(line) > remaining:
            break
        digest.update(line)
        if line.rstrip(b"\r\n") == b"---":
            metadata = decode_definition(bytes(header), SkillMetadata, label="SKILL.md frontmatter")
            if metadata.name != normalize("NFKC", name):
                raise RegistryError("SKILL.md name must match its parent directory.")
            return DiscoveredSkill(name, metadata, digest.hexdigest())
        header.extend(line)
        remaining -= len(line)
    raise RegistryError("SKILL.md frontmatter is missing its close delimiter or exceeds its limit.")


def _frontmatter(stream: BinaryIO, name: str) -> SkillMetadata:
    return _discover_header(stream, name).metadata


def discover_skills(source: Path) -> tuple[DiscoveredSkill, ...]:
    """Inspect immediate Skill directories in an explicitly selected local source."""
    found: dict[str, DiscoveredSkill] = {}
    with open_registry_root(source) as root_fd, os.scandir(root_fd) as entries:
        for index, entry in enumerate(entries):
            if index >= 256:
                raise RegistryError("Skill discovery exceeds the directory entry limit.")
            if entry.is_symlink():
                raise RegistryError("Skill discovery refuses linked source entries.")
            if not entry.is_dir(follow_symlinks=False) or entry.name.startswith("."):
                continue
            with _directory(root_fd, (entry.name,)) as fd:
                try:
                    os.stat("SKILL.md", dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                with open_registry_file(fd, _SKILL_FILE, MANIFEST_LIMIT) as stream:
                    skill = _discover_header(stream, entry.name)
                if skill.metadata.name in found:
                    raise RegistryError("Multiple source entries share a normalized Skill name.")
                found[skill.metadata.name] = skill
    return tuple(found[name] for name in sorted(found))


def read_skill_metadata(skill_dir: Path) -> SkillMetadata:
    """Load bounded frontmatter without decoding the instructions or resources."""
    with (
        open_registry_root(skill_dir) as root_fd,
        open_registry_file(root_fd, _SKILL_FILE, MANIFEST_LIMIT) as stream,
    ):
        return _frontmatter(stream, skill_dir.absolute().name)


@dataclass(frozen=True)
class SkillInstructions:
    body: str
    resources: tuple[str, ...]


def _resource_link(destination: str) -> PurePosixPath | None:
    try:
        url = urlsplit(destination)
        if url.scheme or url.netloc or not url.path:
            return None
        name = unquote(url.path, errors="strict").removeprefix("./")
    except ValueError:
        raise RegistryError("Invalid resource link in Skill instructions.") from None
    if url.query:
        raise RegistryError("Package resource links cannot contain query parameters.")
    path = resource_path(name)
    return None if path == _SKILL_FILE else path


def referenced_resources(body: str, *, text_only: bool = False) -> tuple[PurePosixPath, ...]:
    """Collect Markdown links, images and literal package paths in code spans or on a line.

    Commands, code blocks, HTML and external destinations have no loading semantics.
    """
    refs = set()
    tokens = MarkdownIt("commonmark").parse(body)
    while tokens:
        token = tokens.pop()
        if text_only and token.type in {
            "code_block",
            "code_inline",
            "fence",
            "html_block",
            "html_inline",
            "link_open",
            "image",
        }:
            raise RegistryError("Text-only Skill imports cannot contain code, HTML or links.")
        if token.children:
            tokens.extend(token.children)
        ref = None
        if token.type in {"link_open", "image"}:
            target = token.attrGet("href" if token.type == "link_open" else "src")
            if isinstance(target, str):
                ref = _resource_link(target)
        elif token.type in {"inline", "code_inline"}:
            # The pinned specification also shows a bare script path on its own line.
            for line in token.content.splitlines():
                name = line.strip().removeprefix("./")
                if name.startswith(("scripts/", "references/", "assets/")) and not any(
                    part.isspace() for part in name
                ):
                    refs.add(resource_path(name))
        if ref is not None:
            refs.add(ref)
        if len(refs) > 256:
            raise RegistryError("Skill instructions exceed the distinct reference limit.")
    return tuple(sorted(refs))


def inspect_skill_instructions(skill_dir: Path) -> SkillInstructions:
    """Load instructions and verify declared files in the same source, without reading them."""
    with open_registry_root(skill_dir) as root_fd:
        with open_registry_file(root_fd, _SKILL_FILE, MANIFEST_LIMIT) as stream:
            _frontmatter(stream, skill_dir.absolute().name)
            raw = read_bounded(stream, MANIFEST_LIMIT - stream.tell())
        try:
            body = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise RegistryError("SKILL.md instructions must be UTF-8.") from None
        refs = referenced_resources(body)
        for ref in refs:
            with open_registry_file(root_fd, ref, _RESOURCE_LIMIT):
                pass
        return SkillInstructions(body, tuple(ref.as_posix() for ref in refs))


def read_skill_instructions(skill_dir: Path) -> str:
    """Load the Markdown body after validating frontmatter and its declared local resources."""
    return inspect_skill_instructions(skill_dir).body


def read_skill_resource(skill_dir: Path, resource: str) -> bytes:
    """Read one explicitly requested local resource as bytes."""
    path = resource_path(resource)
    if path == _SKILL_FILE:
        raise RegistryError("Use the Skill metadata or instructions reader for SKILL.md.")
    with open_registry_root(skill_dir) as root_fd:
        with open_registry_file(root_fd, _SKILL_FILE, MANIFEST_LIMIT) as stream:
            _frontmatter(stream, skill_dir.absolute().name)
        with open_registry_file(root_fd, path, _RESOURCE_LIMIT) as stream:
            return read_bounded(stream, _RESOURCE_LIMIT)
