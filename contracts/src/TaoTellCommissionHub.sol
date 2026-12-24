// SPDX-License-Identifier: Apache-2.0
pragma solidity >=0.8.24 <0.9.1;

/**
 * @title TaoTellCommissionHub
 * @notice On-chain commercial primitive for TaoTell on Subtensor EVM (Testnet Chain 945 / Mainnet Chain 964).
 *
 * Subnet owners, stakers, and protocols commission custom probability question families
 * (e.g., "Will SN <netuid>'s moving_price stay above <threshold> for the next N rounds?")
 * and pay a per-round fee in native TAO (or routed into subnet Alpha buyback/burn).
 *
 * Every commission is recorded deterministically on-chain so any independent TaoTell
 * validator can ingest active commissioned families without trusting a centralized server.
 *
 * Fee routing (basis points, summing to 10_000):
 *  - burnShareBp (default 5000 = 50%): routed to the subnet burn / Alpha-buyback vault
 *  - minerPoolBp (default 3000 = 30%): routed to the miner incentive / bounty pool
 *  - treasuryBp  (default 2000 = 20%): routed to protocol operations & archive infrastructure
 */
contract TaoTellCommissionHub {
    uint256 public constant BP = 10_000;
    uint8 public constant METRIC_MOVING_PRICE = 0;
    uint8 public constant METRIC_TAO_IN_EMISSION = 1;
    uint8 public constant METRIC_TAO_RESERVE = 2;
    uint8 public constant METRIC_POOL_PRICE = 3;

    struct Commission {
        uint256 id;
        address sponsor;
        uint16 netuid;
        uint8 metric;
        uint32 horizonHours;
        uint128 thresholdRao;
        uint32 durationRounds;
        uint32 startRound;
        uint256 totalPaidWei;
        bool active;
    }

    address public owner;
    address public burnVault;
    address public minerPool;
    address public treasury;

    uint16 public burnShareBp = 5000;
    uint16 public minerPoolBp = 3000;
    uint16 public treasuryBp = 2000;
    uint256 public feePerRoundWei;

    uint256 public nextCommissionId = 1;
    uint256 public totalBurnRoutedWei;
    uint256 public totalMinerRoutedWei;
    uint256 public totalTreasuryRoutedWei;

    mapping(uint256 => Commission) public commissions;
    mapping(uint16 => uint256[]) private _byNetuid;

    event FamilyCommissioned(
        uint256 indexed id,
        address indexed sponsor,
        uint16 indexed netuid,
        uint8 metric,
        uint32 horizonHours,
        uint128 thresholdRao,
        uint32 startRound,
        uint32 durationRounds,
        uint256 totalPaidWei
    );

    event CommissionCancelled(uint256 indexed id, address indexed sponsor, uint256 refundWei);
    event FeesRouted(uint256 indexed id, uint256 burnWei, uint256 minerWei, uint256 treasuryWei);
    event FeeConfigUpdated(uint256 feePerRoundWei, uint16 burnShareBp, uint16 minerPoolBp, uint16 treasuryBp);

    error NotOwner();
    error InvalidAddress();
    error InvalidMetric();
    error InvalidHorizon();
    error InvalidParams();
    error InsufficientFee(uint256 required, uint256 sent);
    error NotSponsorOrOwner();
    error AlreadyInactive();
    error TransferFailed();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(address _burnVault, address _minerPool, address _treasury, uint256 _feePerRoundWei) {
        if (_burnVault == address(0) || _minerPool == address(0) || _treasury == address(0)) {
            revert InvalidAddress();
        }
        owner = msg.sender;
        burnVault = _burnVault;
        minerPool = _minerPool;
        treasury = _treasury;
        feePerRoundWei = _feePerRoundWei;
    }

    function commissionFamily(
        uint16 netuid,
        uint8 metric,
        uint32 horizonHours,
        uint128 thresholdRao,
        uint32 startRound,
        uint32 durationRounds
    ) external payable returns (uint256 id) {
        if (netuid == 0 || thresholdRao == 0 || durationRounds == 0 || durationRounds > 365 * 4) {
            revert InvalidParams();
        }
        if (metric > METRIC_POOL_PRICE) revert InvalidMetric();
        if (horizonHours != 6 && horizonHours != 24 && horizonHours != 168) revert InvalidHorizon();

        uint256 required = feePerRoundWei * uint256(durationRounds);
        if (msg.value < required) revert InsufficientFee(required, msg.value);

        id = nextCommissionId++;
        commissions[id] = Commission({
            id: id,
            sponsor: msg.sender,
            netuid: netuid,
            metric: metric,
            horizonHours: horizonHours,
            thresholdRao: thresholdRao,
            durationRounds: durationRounds,
            startRound: startRound,
            totalPaidWei: required,
            active: true
        });
        _byNetuid[netuid].push(id);

        _routeFees(id, required);

        // Refund any overpayment cleanly.
        uint256 excess = msg.value - required;
        if (excess > 0) {
            _send(msg.sender, excess);
        }

        emit FamilyCommissioned(
            id,
            msg.sender,
            netuid,
            metric,
            horizonHours,
            thresholdRao,
            startRound,
            durationRounds,
            required
        );
    }

    function cancelCommission(uint256 id) external {
        Commission storage c = commissions[id];
        if (!c.active) revert AlreadyInactive();
        if (msg.sender != c.sponsor && msg.sender != owner) revert NotSponsorOrOwner();
        c.active = false;
        emit CommissionCancelled(id, c.sponsor, 0);
    }

    function setFeeConfig(
        uint256 _feePerRoundWei,
        uint16 _burnShareBp,
        uint16 _minerPoolBp,
        uint16 _treasuryBp
    ) external onlyOwner {
        if (uint256(_burnShareBp) + uint256(_minerPoolBp) + uint256(_treasuryBp) != BP) {
            revert InvalidParams();
        }
        feePerRoundWei = _feePerRoundWei;
        burnShareBp = _burnShareBp;
        minerPoolBp = _minerPoolBp;
        treasuryBp = _treasuryBp;
        emit FeeConfigUpdated(_feePerRoundWei, _burnShareBp, _minerPoolBp, _treasuryBp);
    }

    function commissionIdsForNetuid(uint16 netuid) external view returns (uint256[] memory) {
        return _byNetuid[netuid];
    }

    function isActiveAtRound(uint256 id, uint32 roundIndex) external view returns (bool) {
        Commission storage c = commissions[id];
        return c.active && roundIndex >= c.startRound && roundIndex < c.startRound + c.durationRounds;
    }

    function _routeFees(uint256 id, uint256 amount) internal {
        if (amount == 0) return;
        uint256 burnWei = (amount * burnShareBp) / BP;
        uint256 minerWei = (amount * minerPoolBp) / BP;
        uint256 treasuryWei = amount - burnWei - minerWei;

        totalBurnRoutedWei += burnWei;
        totalMinerRoutedWei += minerWei;
        totalTreasuryRoutedWei += treasuryWei;

        if (burnWei > 0) _send(burnVault, burnWei);
        if (minerWei > 0) _send(minerPool, minerWei);
        if (treasuryWei > 0) _send(treasury, treasuryWei);
        emit FeesRouted(id, burnWei, minerWei, treasuryWei);
    }

    function _send(address to, uint256 amount) internal {
        (bool ok, ) = payable(to).call{value: amount}("");
        if (!ok) revert TransferFailed();
    }
}
