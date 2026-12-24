// SPDX-License-Identifier: Apache-2.0
pragma solidity >=0.8.24 <0.9.1;

import "../src/TaoTellCommissionHub.sol";

interface Vm {
    function prank(address) external;
    function deal(address, uint256) external;
    function expectRevert(bytes4) external;
}

contract TaoTellCommissionHubTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    TaoTellCommissionHub hub;
    address burnVault = address(0xB001);
    address minerPool = address(0xB002);
    address treasury = address(0xB003);
    address sponsor = address(0xA001);

    function setUp() public {
        hub = new TaoTellCommissionHub(burnVault, minerPool, treasury, 0.01 ether);
        vm.deal(sponsor, 10 ether);
    }

    function testCommissionRoutesFeesAndRefundsExcess() public {
        vm.prank(sponsor);
        uint256 id = hub.commissionFamily{value: 0.5 ether}(
            64,
            hub.METRIC_MOVING_PRICE(),
            24,
            50_000_000,
            25,
            28
        );
        assert(id == 1);
        assert(hub.isActiveAtRound(1, 25));
        assert(hub.isActiveAtRound(1, 52));
        assert(!hub.isActiveAtRound(1, 53));
        // 28 rounds * 0.01 ether = 0.28 ether: 50% burn (0.14), 30% miner (0.084), 20% treasury (0.056)
        assert(burnVault.balance == 0.14 ether);
        assert(minerPool.balance == 0.084 ether);
        assert(treasury.balance == 0.056 ether);
        assert(sponsor.balance == 10 ether - 0.28 ether);
    }

    function testRejectsInvalidMetricAndHorizon() public {
        vm.prank(sponsor);
        vm.expectRevert(TaoTellCommissionHub.InvalidMetric.selector);
        hub.commissionFamily{value: 0.1 ether}(64, 9, 24, 1000, 1, 1);

        vm.prank(sponsor);
        vm.expectRevert(TaoTellCommissionHub.InvalidHorizon.selector);
        hub.commissionFamily{value: 0.1 ether}(64, 0, 12, 1000, 1, 1);
    }

    function testCancelMarksInactive() public {
        vm.prank(sponsor);
        uint256 id = hub.commissionFamily{value: 0.04 ether}(64, 0, 24, 1000, 10, 4);
        assert(hub.isActiveAtRound(id, 10));
        vm.prank(sponsor);
        hub.cancelCommission(id);
        assert(!hub.isActiveAtRound(id, 10));
    }
}
