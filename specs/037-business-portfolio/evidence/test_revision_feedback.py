"""T017 design exercise only. No project I/O, host, adapter, or transfer authority."""

import json
from hashlib import sha256
from typing import Literal

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel
from alveo.learning.promotion import Signer, verify_signature
from alveo.quality.drift import Digest, Revision

DOMAIN = b"alveo.company.revision-feedback.v1\0"


def pin(text):
    return sha256(text.encode("ascii")).hexdigest()


def encode(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


class Feedback(ConfigModel):
    request: Digest
    result: Literal["applied", "rejected"]
    revision: Revision | None
    evidence: Digest


GRANTS = (pin("company-disclosure-approval"), pin("software-receive-approval"))


def policy(signer, grants):
    return sha256(encode([*grants, signer.actor, signer.key])).hexdigest()


def assess(current, trusted, wire, signature, *, now=499, recorded=None, grants=GRANTS):
    """Pure design oracle. Current is re-derived from the operator's two scoped approvals."""
    if trusted is None or now >= current["expires"] or policy(trusted, grants) != current["policy"]:
        raise ValueError("Refresh the approval.")
    if wire is None and signature is None:
        return "reconcile"
    if not wire or not signature or len(wire) > 1024:
        raise ValueError("Incomplete or oversized feedback.")
    verify_signature(DOMAIN + wire, trusted, signature)
    result = Feedback.model_validate(decode_document(wire, as_json=True))
    if wire != encode(result.model_dump()) or result.request != sha256(encode(current)).hexdigest():
        raise ValueError("Different plan or noncanonical bytes.")
    if result.result == "applied":
        if (
            result.revision is None
            or result.revision == current["base"]
            or len(result.revision) != len(current["base"])
        ):
            raise ValueError("Expected a new revision.")
    elif result.revision is not None:
        raise ValueError("Rejected work has no applied revision.")
    if recorded is not None:
        if recorded != sha256(wire).hexdigest():
            raise ValueError("Conflicting final receipts.")
        return "same"
    return "reported-" + result.result


@pytest.fixture
def challenge():
    private = Ed25519PrivateKey.generate()
    signer = Signer(actor="target", key=private.public_key().public_bytes_raw().hex())
    request = {
        "company": pin("agency-registration"),
        "software": pin("website-registration"),
        "brief": pin("approved-v1"),
        "task": pin("work-item-and-acceptance-criteria"),
        "base": "a" * 40,
        "policy": policy(signer, GRANTS),
        "nonce": pin("unique-dispatch"),
        "expires": 500,
    }
    receipt = {
        "request": sha256(encode(request)).hexdigest(),
        "result": "applied",
        "revision": "b" * 40,
        "evidence": pin("target-approval-and-tests"),
    }
    wire = encode(receipt)
    return private, signer, request, receipt, wire, private.sign(DOMAIN + wire)


def test_receipt_is_informational_and_idempotent(challenge):
    _, signer, request, _, wire, signature = challenge
    assert assess(request, signer, wire, signature) == "reported-applied"
    assert assess(request, signer, wire, signature, recorded=sha256(wire).hexdigest()) == "same"
    with pytest.raises(ValueError):
        assess(request, signer, wire, signature, recorded=pin("conflict"))


@pytest.mark.parametrize(
    "field", ["company", "software", "brief", "task", "base", "policy", "nonce", "expires"]
)
def test_current_approval_must_still_match(challenge, field):
    _, signer, request, _, wire, signature = challenge
    value = 600 if field == "expires" else pin("changed")[: len(request[field])]
    with pytest.raises(ValueError):
        assess({**request, field: value}, signer, wire, signature)


@pytest.mark.parametrize("reason", ["expired", "revoked", "wrong-key", "other-purpose", "changed"])
def test_signature_and_authority_are_independent(challenge, reason):
    private, signer, request, receipt, wire, signature = challenge
    if reason == "wrong-key":
        signature = Ed25519PrivateKey.generate().sign(DOMAIN + wire)
    if reason == "other-purpose":
        signature = private.sign(b"other-purpose\0" + wire)
    if reason == "changed":
        wire = encode({**receipt, "revision": "c" * 40})
    with pytest.raises(ValueError):
        assess(
            request,
            None if reason == "revoked" else signer,
            wire,
            signature,
            now=500 if reason == "expired" else 499,
        )


@pytest.mark.parametrize(
    "patch",
    [
        {"revision": None},
        {"evidence": None},
        {"revision": "a" * 40},
        {"result": "published"},
        {"result": "rejected"},
        {"command": "run"},
        {"customer": "fictional"},
        {"revision": "main"},
        {"result": "unknown"},
    ],
)
def test_even_the_trusted_key_cannot_expand_the_projection(challenge, patch):
    private, signer, request, receipt, _, _ = challenge
    wire = encode({**receipt, **patch})
    with pytest.raises(ValueError):
        assess(request, signer, wire, private.sign(DOMAIN + wire))


def test_uncertain_delivery_requires_reconciliation(challenge):
    private, signer, request, receipt, _, _ = challenge
    assert assess(request, signer, None, None) == "reconcile"
    wire = encode({**receipt, "result": "rejected", "revision": None})
    assert assess(request, signer, wire, private.sign(DOMAIN + wire)) == "reported-rejected"
    duplicate = wire[:-1] + b',"revision":null}'
    with pytest.raises(ValueError):
        assess(request, signer, duplicate, private.sign(DOMAIN + duplicate))


def test_rotated_receiver_cannot_countersign_existing_request(challenge):
    _, _, request, _, wire, _ = challenge
    replacement = Ed25519PrivateKey.generate()
    signer = Signer(actor="target", key=replacement.public_key().public_bytes_raw().hex())
    with pytest.raises(ValueError):
        assess(request, signer, wire, replacement.sign(DOMAIN + wire))


@pytest.mark.parametrize("reason", ["missing-wire", "missing-signature", "oversize", "whitespace"])
def test_require_a_complete_bounded_canonical_response(challenge, reason):
    private, signer, request, _, wire, _ = challenge
    if reason == "oversize":
        wire = wire.ljust(1025)
    elif reason == "whitespace":
        wire += b" "
    signature = private.sign(DOMAIN + wire)
    with pytest.raises(ValueError):
        assess(
            request,
            signer,
            None if reason == "missing-wire" else wire,
            None if reason == "missing-signature" else signature,
        )


def test_second_terminal_outcome_does_not_overwrite_the_first(challenge):
    private, signer, request, receipt, wire, _ = challenge
    rejected = encode({**receipt, "result": "rejected", "revision": None})
    with pytest.raises(ValueError, match="Conflicting"):
        assess(
            request,
            signer,
            rejected,
            private.sign(DOMAIN + rejected),
            recorded=sha256(wire).hexdigest(),
        )


def test_revision_uses_the_approved_object_format(challenge):
    private, signer, request, receipt, _, _ = challenge
    request["base"] = "a" * 64
    receipt["request"] = sha256(encode(request)).hexdigest()
    wire = encode(receipt)
    with pytest.raises(ValueError, match="revision"):
        assess(request, signer, wire, private.sign(DOMAIN + wire))
    wire = encode({**receipt, "revision": "b" * 64})
    assert assess(request, signer, wire, private.sign(DOMAIN + wire)) == "reported-applied"


@pytest.mark.parametrize("side", [0, 1])
def test_either_grant_change_invalidates_the_old_challenge(challenge, side):
    _, signer, request, _, wire, signature = challenge
    grants = list(GRANTS)
    grants[side] = pin("new-grant")
    with pytest.raises(ValueError):
        assess(request, signer, wire, signature, grants=grants)
