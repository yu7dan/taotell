from __future__ import annotations

import pytest

from taotell.mechanism.chain import NETWORKS, capture_chain_fields, read_subnet
from taotell.mechanism.rpc import SubstrateRpc

pytestmark = pytest.mark.live


def test_finney_returns_the_four_fields_for_two_netuids():
    captured = capture_chain_fields([64, 42], network="mainnet")
    assert captured["chain"] == "Bittensor"
    assert captured["finalized"] is True
    assert captured["block"] > 0
    assert captured["endpoint"] == NETWORKS["mainnet"]
    for netuid in ("64", "42"):
        subnet = captured["subnets"][netuid]
        assert subnet["exists"] is True
        assert subnet["registered_miners"] > 0
        assert subnet["uid_count_emission"] == subnet["registered_miners"]
        assert subnet["uid_count_permits"] == subnet["registered_miners"]
        assert 0 <= subnet["validators"] <= subnet["registered_miners"]
        assert subnet["emission_total_rao"] > 0
        assert 0 < subnet["top1_of_earning"] <= 1
        assert subnet["error"] is None


def test_two_reads_at_the_same_block_are_identical():
    with SubstrateRpc(NETWORKS["mainnet"]) as rpc:
        block_hash = rpc.finalized_head()
        first = read_subnet(rpc, 64, block_hash)
        second = read_subnet(rpc, 64, block_hash)
    assert first == second
    assert first.exists is True


def test_missing_netuid_is_reported_not_guessed():
    with SubstrateRpc(NETWORKS["mainnet"]) as rpc:
        block_hash = rpc.finalized_head()
        subnet = read_subnet(rpc, 65534, block_hash)
    assert subnet.exists is False
    assert subnet.registered_miners is None
    assert subnet.error is not None


def test_testnet_endpoint_is_readable():
    captured = capture_chain_fields([1], network="testnet")
    assert captured["chain"] == "Bittensor"
    assert captured["block"] > 0
    subnet = captured["subnets"]["1"]
    assert subnet["exists"] is True
    assert subnet["registered_miners"] is not None
