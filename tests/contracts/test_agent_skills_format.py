import pytest

from alveo.registry import (
    RegistryError,
    discover_skills,
    read_skill_instructions,
    read_skill_resource,
)


def test_unicode_metadata_discovery_and_explicit_inert_resource_loading(tmp_path):
    root = tmp_path.resolve()
    skill = root / "café-check"
    skill.mkdir()
    prefix = (
        "---\nname: café-check\ndescription: Check text.\n"
        "compatibility: Offline\nlicense: MIT\nallowed-tools: Read\n---\n"
    )
    (skill / "SKILL.md").write_bytes(prefix.encode() + b"\xff")
    (skill / "scripts").mkdir()
    script = skill / "scripts/check.py"
    script.write_bytes(b"raise RuntimeError('never execute')")
    (observed,) = discover_skills(root)
    assert observed.directory == "café-check"
    assert observed.metadata.license == "MIT" and observed.metadata.compatibility == "Offline"
    assert observed.metadata.allowed_tools == "Read"
    assert len(observed.frontmatter_sha256) == 64
    with pytest.raises(RegistryError, match="UTF-8"):
        read_skill_instructions(skill)
    assert read_skill_resource(skill, "scripts/check.py") == script.read_bytes()
    with pytest.raises(RegistryError):
        read_skill_resource(skill, "../other")
    (skill / "SKILL.md").write_bytes(prefix.encode() + b"Pay attention.")
    assert discover_skills(root) == (observed,)
    assert read_skill_instructions(skill) == "Pay attention."


def test_invalid_or_ambiguous_names_rejected_without_following_links(tmp_path):
    root = tmp_path.resolve()
    folder = root / "wrong--name"
    folder.mkdir()
    (folder / "SKILL.md").write_text("---\nname: wrong--name\ndescription: Invalid\n---\n")
    with pytest.raises(RegistryError):
        discover_skills(root)


def test_explicit_folder_and_bundled_resources_remain_confined(tmp_path):
    root = tmp_path.resolve()
    skill = root / "review"
    skill.mkdir()
    (skill / "SKILL.md").write_text("---\nname: review\ndescription: Review.\n---\n")
    for section in ("assets", "references"):
        directory = skill / section
        directory.mkdir()
        (directory / "sample").write_bytes(b"fixture")
        assert read_skill_resource(skill, f"{section}/sample") == b"fixture"
    (skill / "copy").symlink_to(root)
    with pytest.raises(RegistryError):
        read_skill_resource(skill, "copy/review/SKILL.md")
    (root / "shortcut").symlink_to(skill)
    with pytest.raises(RegistryError, match="linked"):
        discover_skills(root)


def test_activation_resolves_referenced_resources_without_loading_contents(tmp_path, monkeypatch):
    from alveo.registry import skills

    skill = tmp_path.resolve() / "review"
    skill.mkdir()
    prefix = "---\nname: review\ndescription: Check files.\n---\n"
    body = (
        "Read [guidance][ref] and `scripts/check.py`.\n"
        "Run the packaged check:\nscripts/verify.py\n"
        "![diagram](assets/picture%20one.bin)\n\n"
        "[ref]: ./references/guide.md#details\n"
        "[External](https://example.org/doc) [section](#internal)\n"
    )
    (skill / "SKILL.md").write_text(prefix + body)
    assert discover_skills(skill.parent)[0].metadata.name == "review"
    with pytest.raises(RegistryError):
        read_skill_instructions(skill)
    for name in (
        "references/guide.md",
        "scripts/check.py",
        "scripts/verify.py",
        "assets/picture one.bin",
    ):
        resource = skill / name
        resource.parent.mkdir(exist_ok=True)
        resource.write_bytes(b"\xff")
    real_read = skills.read_bounded
    reads = []

    def observe(stream, limit):
        reads.append(limit)
        return real_read(stream, limit)

    monkeypatch.setattr(skills, "read_bounded", observe)
    activation = skills.inspect_skill_instructions(skill)
    assert activation.body == body
    assert activation.resources == (
        "assets/picture one.bin",
        "references/guide.md",
        "scripts/check.py",
        "scripts/verify.py",
    )
    assert len(reads) == 1
    assert skills.read_skill_resource(skill, "assets/picture one.bin") == b"\xff"


@pytest.mark.parametrize("target", ["../outside.md", "%2e%2e/outside.md", "linked.md"])
def test_activation_refuses_unsafe_referenced_resource(tmp_path, target):
    skill = tmp_path.resolve() / "review"
    skill.mkdir()
    (tmp_path / "outside.md").write_text("outside")
    (skill / "linked.md").symlink_to(tmp_path / "outside.md")
    (skill / "SKILL.md").write_text(f"---\nname: review\ndescription: Check.\n---\n[doc]({target})")
    with pytest.raises(RegistryError):
        read_skill_instructions(skill)
