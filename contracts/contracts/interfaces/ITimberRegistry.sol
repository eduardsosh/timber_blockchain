// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title Registry of participants, forest plots, felling permits and deforestation checks.
/// @notice Interface agreed in docs/contract-spec.md. Implemented by TimberRegistry.sol (WP1).
/// @dev Role violations revert with OpenZeppelin's AccessControlUnauthorizedAccount(account, role).
///      Volumes are litres (1 m3 = 1000). Hashes are SHA-256. Ids start at 1; 0 means "none".
interface ITimberRegistry {
    struct Participant {
        string name;
        bytes32 role; // 0 if not registered
    }

    struct Plot {
        address owner;
        bytes32 geoHash; // SHA-256 of the GeoJSON polygon stored off-chain
        string label; // e.g. cadastral number or "Plot A"
        bool checkDone;
        bool checkPassed;
        uint64 checkedAt;
        bytes32 evidenceHash; // SHA-256 of the satellite check report
    }

    /// @dev Mirrors a State Forest Service felling permit ("apliecinajums koku cirsanai", MK Nr. 935
    ///      p.74), which lists one or more felling sites (plots). plannedVolumes[i] is the planned
    ///      felling volume for plotIds[i] from the permit application (p.76.4, forest inventory data).
    ///      It is used as a per-plot plausibility cap, see docs/decisions/0009.
    struct Permit {
        address harvester; // holder of the cutting rights (ADR-0011)
        uint256[] plotIds;
        uint256[] plannedVolumes; // litres, per plot
        uint256[] usedVolumes; // litres, per plot
        uint64 validUntil;
        bytes32 docHash;
    }

    // ---- errors ----
    error AlreadyRegistered(address account);
    error UnknownParticipant(address account);
    error MissingGeolocation();
    error UnknownPlot(uint256 plotId);
    error UnknownPermit(uint256 permitId);
    error NotHarvester(address account);
    error InvalidVolume();
    error EmptyPlotList();
    error LengthMismatch();
    error DuplicatePlot(uint256 plotId);
    error PlotNotInPermit(uint256 permitId, uint256 plotId);
    error PlotAlreadyPermitted(uint256 plotId, uint256 permitId);
    error PermitVolumeExceeded(uint256 permitId, uint256 plotId, uint256 requested, uint256 remaining);
    error OnlyBatchToken();
    error BatchTokenAlreadySet();

    // ---- events ----
    event ParticipantRegistered(address indexed account, bytes32 indexed role, string name);
    event PlotRegistered(uint256 indexed plotId, address indexed owner, bytes32 geoHash, string label);
    event CheckRecorded(uint256 indexed plotId, bool passed, bytes32 evidenceHash);
    event PermitRecorded(
        uint256 indexed permitId,
        address indexed harvester,
        uint256[] plotIds,
        uint256[] plannedVolumes,
        uint64 validUntil
    );

    // ---- admin ----
    /// @notice Register a company and grant its role. Admin only.
    function registerParticipant(address account, bytes32 role, string calldata name) external;

    /// @notice Wire the BatchToken contract (allowed to call consumePermitVolume). Admin only, once.
    function setBatchToken(address batchToken) external;

    // ---- forest owner ----
    /// @notice Register a forest plot owned by the sender. FOREST_OWNER only.
    function registerPlot(bytes32 geoHash, string calldata label) external returns (uint256 plotId);

    // ---- oracle (mock State Forest Service / satellite service) ----
    /// @notice Record the result of the 2020 deforestation cut-off check. ORACLE only. Overwrites.
    function recordCheck(uint256 plotId, bool passed, bytes32 evidenceHash) external;

    /// @notice Record a felling permit issued by the State Forest Service. ORACLE only.
    /// @dev Reverts PlotAlreadyPermitted if a plot's latest permit is still valid (no double caps).
    function recordPermit(
        address harvester,
        uint256[] calldata plotIds,
        uint256[] calldata plannedVolumes,
        uint64 validUntil,
        bytes32 docHash
    ) external returns (uint256 permitId);

    // ---- BatchToken only ----
    /// @notice Use up planned volume per plot when log batches are minted. BatchToken only.
    function consumePermitVolume(
        uint256 permitId,
        uint256[] calldata plotIds,
        uint256[] calldata volumes
    ) external;

    // ---- views ----
    function participant(address account) external view returns (Participant memory);
    function getPlot(uint256 plotId) external view returns (Plot memory);
    function getPermit(uint256 permitId) external view returns (Permit memory);
    function plotCount() external view returns (uint256);
    function permitCount() external view returns (uint256);
    function permitCoversPlot(uint256 permitId, uint256 plotId) external view returns (bool);
    /// @notice Planned minus used volume of plotId under permitId (reverts PlotNotInPermit).
    function remainingVolume(uint256 permitId, uint256 plotId) external view returns (uint256);
    /// @notice Most recent permit recorded for the plot, 0 if none.
    function latestPermitOf(uint256 plotId) external view returns (uint256);
    /// @notice Permit exists and block.timestamp <= validUntil.
    function isPermitValid(uint256 permitId) external view returns (bool);
    /// @notice geoHash set AND check done and passed AND at least one permit was ever recorded
    ///         for the plot. Deliberately NOT "permit still valid": see docs/decisions/0010.
    function isPlotCompliant(uint256 plotId) external view returns (bool);
}
