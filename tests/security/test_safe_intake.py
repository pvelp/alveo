from __future__ import annotations

import hashlib
import io
import json
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml
from typer.testing import CliRunner

from alveo.cli import app

if TYPE_CHECKING:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def signer() -> Ed25519PrivateKey:
    ed25519 = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    return ed25519.Ed25519PrivateKey.generate()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def archive(
    entries: list[tuple[str, bytes, bytes]], *, format: int = tarfile.USTAR_FORMAT
) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=format) as tar:
        for path, data, kind in entries:
            member = tarfile.TarInfo(path)
            member.type = kind
            member.mode = 0o777
            if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
                member.linkname = "../../outside"
            elif kind == tarfile.REGTYPE:
                member.size = len(data)
            tar.addfile(member, io.BytesIO(data) if kind == tarfile.REGTYPE else None)
    return output.getvalue()


def pin(name: str, data: bytes) -> dict[str, object]:
    return {"path": name, "size": len(data), "sha256": sha256(data)}


def provenance(package: str) -> dict[str, str]:
    return {
        "package": package,
        "version": "1.0.0",
        "source": "local-catalog",
        "revision_sha256": "1" * 64,
        "license": "MIT",
    }


def inputs(
    root: Path,
    data: bytes,
    files: list[dict[str, object]],
    *,
    signing_identity: Ed25519PrivateKey | None = None,
    dependencies: tuple[dict[str, str], ...] = (),
    approved_dependencies: tuple[dict[str, str], ...] = (),
) -> list[str]:
    source = root / "bundle.tar"
    source.write_bytes(data)
    release_lock = root / "bundle.lock.json"
    contents = json.dumps(
        {
            "schema_version": 1,
            "archive_sha256": sha256(data),
            "provenance": provenance("example-package"),
            "dependencies": dependencies,
            "files": files,
        }
    ).encode()
    release_lock.write_bytes(contents)
    trust = root / "trust.json"
    authority: dict[str, object] = {
        "schema_version": 1,
        "lock_sha256": sha256(contents),
        "dependencies": approved_dependencies,
        "allow_unsigned_local": signing_identity is None,
    }
    args = ["registry", "bundle", str(source), "--lock", str(release_lock), "--trust", str(trust)]
    if signing_identity is not None:
        authority["signing_public_key"] = signing_identity.public_key().public_bytes_raw().hex()
        signature = root / "bundle.sig"
        signature.write_bytes(signing_identity.sign(contents))
        args += ["--signature", str(signature)]
    trust.write_text(json.dumps(authority))
    return args


def test_real_signed_package_is_checked_then_staged_without_executable_permissions(tmp_path: Path):
    runner = CliRunner()
    payload = b"reviewed package content\n"
    license_text = b"original attribution\n"
    data = archive(
        [
            ("resources", b"", tarfile.DIRTYPE),
            ("resources/info.md", payload, tarfile.REGTYPE),
            ("LICENSE", license_text, tarfile.REGTYPE),
        ]
    )
    dependency = provenance("reviewed-dependency")
    args = inputs(
        tmp_path,
        data,
        [pin("resources/info.md", payload), pin("LICENSE", license_text)],
        signing_identity=signer(),
        dependencies=(dependency,),
        approved_dependencies=(dependency,),
    )
    target = tmp_path / "staged"
    preview = runner.invoke(app, [*args, "--stage", str(target)])
    assert preview.exit_code == 0, preview.output
    result = json.loads(preview.stdout)
    assert result["trust"] == "ed25519"
    assert result["provenance"] == provenance("example-package")
    assert not target.exists()
    assert (
        runner.invoke(app, [*args, "--stage", str(target), "--approve-plan", "0" * 64]).exit_code
        == 2
    )
    assert not target.exists()
    approved = [*args, "--stage", str(target), "--approve-plan", result["digest"]]
    applied = runner.invoke(app, approved)
    assert applied.exit_code == 0, applied.output
    assert (target / "resources/info.md").read_bytes() == payload
    assert (target / "LICENSE").read_bytes() == license_text
    assert (target / "resources/info.md").stat().st_mode & 0o777 == 0o600
    assert runner.invoke(app, approved).exit_code == 2
    assert not list(tmp_path.glob(".bundle-intake-*"))


@pytest.mark.parametrize(
    "entries",
    [
        [("../outside", b"x", tarfile.REGTYPE)],
        [("/absolute", b"x", tarfile.REGTYPE)],
        [("safe", b"", tarfile.SYMTYPE)],
        [("safe", b"", tarfile.LNKTYPE)],
        [("safe", b"", tarfile.FIFOTYPE)],
        [("safe", b"x", tarfile.REGTYPE), ("safe", b"x", tarfile.REGTYPE)],
        [("CON.txt", b"x", tarfile.REGTYPE)],
    ],
)
def test_unsafe_archive_members_are_refused_before_any_destination_write(tmp_path: Path, entries):
    args = inputs(tmp_path, archive(entries), [pin("safe", b"x")])
    target = tmp_path / "owned"
    result = CliRunner().invoke(app, [*args, "--stage", str(target)])
    assert result.exit_code == 2
    assert not target.exists() and not list(tmp_path.glob(".bundle-intake-*"))


@pytest.mark.parametrize("paths", [("Docs/one", "docs/two"), ("folder", "folder/inside")])
def test_pinned_files_cannot_collide_by_case_or_with_a_directory(tmp_path: Path, paths):
    entries = [(path, b"verified bytes", tarfile.REGTYPE) for path in paths]
    args = inputs(tmp_path, archive(entries), [pin(path, b"verified bytes") for path in paths])
    rejected = CliRunner().invoke(app, args)
    assert rejected.exit_code == 2 and "collision" in rejected.output


def test_required_signature_never_falls_back_to_an_unsigned_bundle(tmp_path: Path):
    tar = archive([("doc.md", b"unchanged bytes", tarfile.REGTYPE)])
    runner = CliRunner()
    args = inputs(tmp_path, tar, [pin("doc.md", b"unchanged bytes")], signing_identity=signer())
    assert runner.invoke(app, args).exit_code == 0
    refused = runner.invoke(app, args[:-2])
    assert refused.exit_code == 2 and "signature" in refused.output
    (tmp_path / "bundle.sig").write_bytes(signer().sign(b"different lock"))
    refused = runner.invoke(app, args)
    assert refused.exit_code == 2 and "signature" in refused.output


def test_file_pins_and_independent_dependency_pins_are_mandatory(tmp_path: Path):
    tar = archive([("doc.md", b"unchanged bytes", tarfile.REGTYPE)])
    runner = CliRunner()
    args = inputs(tmp_path, tar, [pin("doc.md", b"altered bytes")])
    refused = runner.invoke(app, args)
    assert refused.exit_code == 2 and "file" in refused.output
    args = inputs(
        tmp_path, tar, [pin("doc.md", b"unchanged bytes")], dependencies=(provenance("extra"),)
    )
    refused = runner.invoke(app, args)
    assert refused.exit_code == 2 and "dependencies" in refused.output


def test_tar_bytes_per_member_and_count_are_bounded(tmp_path: Path):
    runner = CliRunner()
    big = b"x" * (2 * 1024 * 1024 + 1)
    args = inputs(tmp_path, archive([("large", big, tarfile.REGTYPE)]), [pin("large", big)])
    assert runner.invoke(app, args).exit_code == 2
    directories = [f"entry-{i}" for i in range(129)]
    files = [f"{directory}/leaf" for directory in directories]
    archive_members = [
        *((directory, b"", tarfile.DIRTYPE) for directory in directories),
        *((leaf, b"", tarfile.REGTYPE) for leaf in files),
    ]
    args = inputs(tmp_path, archive(archive_members), [pin(name, b"") for name in files])
    refused = runner.invoke(app, args)
    assert refused.exit_code == 2 and "member limit" in refused.output
    args = inputs(tmp_path, b"x" * (16 * 1024 * 1024 + 1), [pin("safe", b"")])
    assert runner.invoke(app, args).exit_code == 2


@pytest.mark.parametrize(
    "suffix,raw",
    [
        ("json", b'{"schema_version":1,"schema_version":1}'),
        ("yaml", b"default: &anchor [one]\nreplacement: *anchor\n"),
    ],
)
def test_lock_documents_reject_duplicates_and_unsafe_yaml_even_if_pinned(tmp_path, suffix, raw):
    tar = archive([("doc.md", b"unchanged bytes", tarfile.REGTYPE)])
    args = inputs(tmp_path, tar, [pin("doc.md", b"unchanged bytes")])
    replacement = tmp_path / f"modified.{suffix}"
    replacement.write_bytes(raw)
    args[args.index("--lock") + 1] = str(replacement)
    trust = tmp_path / "trust.json"
    old = json.loads(trust.read_text())
    trust.write_text(json.dumps({**old, "lock_sha256": sha256(raw)}))
    rejected = CliRunner().invoke(app, args)
    assert rejected.exit_code == 2 and "unsafe" in rejected.output


def test_owner_pinned_bundle_accepts_the_same_schema_in_safe_yaml(tmp_path: Path) -> None:
    raw = archive([("doc.md", b"verified bytes", tarfile.REGTYPE)])
    args = inputs(tmp_path, raw, [pin("doc.md", b"verified bytes")])
    lock_path = tmp_path / "bundle.lock.yaml"
    lock_path.write_text(yaml.safe_dump(json.loads((tmp_path / "bundle.lock.json").read_text())))
    trust_path = tmp_path / "trust.yaml"
    trust = json.loads((tmp_path / "trust.json").read_text())
    trust["lock_sha256"] = sha256(lock_path.read_bytes())
    trust_path.write_text(yaml.safe_dump(trust))
    args[args.index("--lock") + 1] = str(lock_path)
    args[args.index("--trust") + 1] = str(trust_path)
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["trust"] == "owner-pinned-local"


@pytest.mark.parametrize("format", [tarfile.GNU_FORMAT, tarfile.PAX_FORMAT])
def test_extended_tar_headers_are_refused_before_metadata_processing(tmp_path, monkeypatch, format):
    path = "a" * 101
    tar = archive([(path, b"reviewed bytes", tarfile.REGTYPE)], format=format)
    args = inputs(tmp_path, tar, [pin(path, b"reviewed bytes")])

    def unexpected_extension(*_args, **_kwargs):
        raise AssertionError("An extension parser was invoked.")

    monkeypatch.setattr(tarfile.TarInfo, "_proc_gnulong", unexpected_extension)
    monkeypatch.setattr(tarfile.TarInfo, "_proc_pax", unexpected_extension)
    rejected = CliRunner().invoke(app, args)
    assert rejected.exit_code == 2 and "header" in rejected.output


def test_extra_nonzero_archive_trailer_is_not_silently_discarded(tmp_path: Path) -> None:
    tar = archive([("doc.md", b"verified bytes", tarfile.REGTYPE)]) + b"x" * 512
    args = inputs(tmp_path, tar, [pin("doc.md", b"verified bytes")])
    rejected = CliRunner().invoke(app, args)
    assert rejected.exit_code == 2 and "trailer" in rejected.output


def test_concurrent_publication_keeps_one_exact_staging_directory(tmp_path: Path) -> None:
    from alveo.security.intake import IntakeError, inspect_bundle

    data = b"locked file bytes"
    archive_path = tmp_path / "bundle.tar"
    lock_path = tmp_path / "bundle.lock.json"
    trust_path = tmp_path / "trust.json"
    target = tmp_path / "staged"
    inputs(tmp_path, archive([("doc.md", data, tarfile.REGTYPE)]), [pin("doc.md", data)])
    receipt = inspect_bundle(archive_path, lock_path, trust_path, stage=target)

    def publish() -> str:
        try:
            result = inspect_bundle(
                archive_path,
                lock_path,
                trust_path,
                stage=target,
                approve_plan=str(receipt["digest"]),
            )
        except IntakeError as exc:
            assert "already exists" in str(exc)
            return "conflict"
        return str(result["status"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: publish(), range(2))) == ["conflict", "staged"]
    assert (target / "doc.md").read_bytes() == data
    assert not list(tmp_path.glob(".bundle-intake-*"))
