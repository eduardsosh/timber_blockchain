// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

import {ITimberRegistry} from "./interfaces/ITimberRegistry.sol";
import {Roles} from "./interfaces/Roles.sol";

/// @title Participants, forest plots, felling permits and deforestation checks. Rules: docs/contract-spec.md.
/// @notice The ORACLE account is a mock of the State Forest Service and the satellite check service.
contract TimberRegistry is AccessControl, ITimberRegistry {
    bytes32 public constant FOREST_OWNER = Roles.FOREST_OWNER;
    bytes32 public constant HARVESTER = Roles.HARVESTER;
    bytes32 public constant HAULIER = Roles.HAULIER;
    bytes32 public constant SAWMILL = Roles.SAWMILL;
    bytes32 public constant EXPORTER = Roles.EXPORTER;
    bytes32 public constant AUDITOR = Roles.AUDITOR;
    bytes32 public constant ORACLE = Roles.ORACLE;

    address public batchToken;

    mapping(address => Participant) private _participants;
    mapping(uint256 => Plot) private _plots;
    mapping(uint256 => Permit) private _permits;
    mapping(uint256 => uint256) private _latestPermit;
    uint256 private _plotCount;
    uint256 private _permitCount;

    constructor() {
        _grantRole(DEFAULT_ADMIN_ROLE, msg.sender);
    }

    /// @inheritdoc ITimberRegistry
    function registerParticipant(
        address account,
        bytes32 role,
        string calldata name
    ) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (_participants[account].role != bytes32(0)) revert AlreadyRegistered(account);
        _participants[account] = Participant(name, role);
        _grantRole(role, account);
        emit ParticipantRegistered(account, role, name);
    }

    /// @inheritdoc ITimberRegistry
    function setBatchToken(address batchToken_) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (batchToken != address(0)) revert BatchTokenAlreadySet();
        batchToken = batchToken_;
    }

    /// @inheritdoc ITimberRegistry
    function registerPlot(
        bytes32 geoHash,
        string calldata label
    ) external onlyRole(FOREST_OWNER) returns (uint256 plotId) {
        if (geoHash == bytes32(0)) revert MissingGeolocation();
        plotId = ++_plotCount;
        Plot storage plot = _plots[plotId];
        plot.owner = msg.sender;
        plot.geoHash = geoHash;
        plot.label = label;
        emit PlotRegistered(plotId, msg.sender, geoHash, label);
    }

    /// @inheritdoc ITimberRegistry
    function recordCheck(uint256 plotId, bool passed, bytes32 evidenceHash) external onlyRole(ORACLE) {
        Plot storage plot = _requirePlot(plotId);
        plot.checkDone = true;
        plot.checkPassed = passed;
        plot.checkedAt = uint64(block.timestamp);
        plot.evidenceHash = evidenceHash;
        emit CheckRecorded(plotId, passed, evidenceHash);
    }

    /// @inheritdoc ITimberRegistry
    function recordPermit(
        address harvester,
        uint256[] calldata plotIds,
        uint256[] calldata plannedVolumes,
        uint64 validUntil,
        bytes32 docHash
    ) external onlyRole(ORACLE) returns (uint256 permitId) {
        if (_participants[harvester].role != HARVESTER) revert NotHarvester(harvester);
        if (plotIds.length == 0) revert EmptyPlotList();
        if (plotIds.length != plannedVolumes.length) revert LengthMismatch();
        for (uint256 i = 0; i < plotIds.length; i++) {
            for (uint256 j = 0; j < i; j++) {
                if (plotIds[j] == plotIds[i]) revert DuplicatePlot(plotIds[i]);
            }
        }
        for (uint256 i = 0; i < plotIds.length; i++) {
            _requirePlot(plotIds[i]);
        }
        for (uint256 i = 0; i < plannedVolumes.length; i++) {
            if (plannedVolumes[i] == 0) revert InvalidVolume();
        }

        permitId = ++_permitCount;
        for (uint256 i = 0; i < plotIds.length; i++) {
            uint256 latest = _latestPermit[plotIds[i]];
            if (isPermitValid(latest)) revert PlotAlreadyPermitted(plotIds[i], latest);
            _latestPermit[plotIds[i]] = permitId;
        }

        Permit storage permit = _permits[permitId];
        permit.harvester = harvester;
        permit.plotIds = plotIds;
        permit.plannedVolumes = plannedVolumes;
        permit.usedVolumes = new uint256[](plotIds.length);
        permit.validUntil = validUntil;
        permit.docHash = docHash;
        emit PermitRecorded(permitId, harvester, plotIds, plannedVolumes, validUntil);
    }

    /// @inheritdoc ITimberRegistry
    function consumePermitVolume(
        uint256 permitId,
        uint256[] calldata plotIds,
        uint256[] calldata volumes
    ) external {
        if (msg.sender != batchToken) revert OnlyBatchToken();
        Permit storage permit = _requirePermit(permitId);
        if (plotIds.length != volumes.length) revert LengthMismatch();
        for (uint256 i = 0; i < plotIds.length; i++) {
            uint256 k = _plotIndex(permit, permitId, plotIds[i]);
            uint256 remaining = permit.plannedVolumes[k] - permit.usedVolumes[k];
            if (volumes[i] > remaining) {
                revert PermitVolumeExceeded(permitId, plotIds[i], volumes[i], remaining);
            }
            permit.usedVolumes[k] += volumes[i];
        }
    }

    /// @inheritdoc ITimberRegistry
    function participant(address account) external view returns (Participant memory) {
        return _participants[account];
    }

    /// @inheritdoc ITimberRegistry
    function getPlot(uint256 plotId) external view returns (Plot memory) {
        return _requirePlot(plotId);
    }

    /// @inheritdoc ITimberRegistry
    function getPermit(uint256 permitId) external view returns (Permit memory) {
        return _requirePermit(permitId);
    }

    /// @inheritdoc ITimberRegistry
    function plotCount() external view returns (uint256) {
        return _plotCount;
    }

    /// @inheritdoc ITimberRegistry
    function permitCount() external view returns (uint256) {
        return _permitCount;
    }

    /// @inheritdoc ITimberRegistry
    function permitCoversPlot(uint256 permitId, uint256 plotId) external view returns (bool) {
        uint256[] storage plotIds = _requirePermit(permitId).plotIds;
        for (uint256 i = 0; i < plotIds.length; i++) {
            if (plotIds[i] == plotId) return true;
        }
        return false;
    }

    /// @inheritdoc ITimberRegistry
    function remainingVolume(uint256 permitId, uint256 plotId) external view returns (uint256) {
        Permit storage permit = _requirePermit(permitId);
        uint256 k = _plotIndex(permit, permitId, plotId);
        return permit.plannedVolumes[k] - permit.usedVolumes[k];
    }

    /// @inheritdoc ITimberRegistry
    function latestPermitOf(uint256 plotId) external view returns (uint256) {
        return _latestPermit[plotId];
    }

    /// @inheritdoc ITimberRegistry
    function isPermitValid(uint256 permitId) public view returns (bool) {
        return permitId != 0 && permitId <= _permitCount && block.timestamp <= _permits[permitId].validUntil;
    }

    /// @inheritdoc ITimberRegistry
    function isPlotCompliant(uint256 plotId) external view returns (bool) {
        Plot storage plot = _requirePlot(plotId);
        return plot.geoHash != bytes32(0) && plot.checkDone && plot.checkPassed && _latestPermit[plotId] != 0;
    }

    function _requirePlot(uint256 plotId) private view returns (Plot storage) {
        if (plotId == 0 || plotId > _plotCount) revert UnknownPlot(plotId);
        return _plots[plotId];
    }

    function _requirePermit(uint256 permitId) private view returns (Permit storage) {
        if (permitId == 0 || permitId > _permitCount) revert UnknownPermit(permitId);
        return _permits[permitId];
    }

    function _plotIndex(Permit storage permit, uint256 permitId, uint256 plotId) private view returns (uint256) {
        for (uint256 i = 0; i < permit.plotIds.length; i++) {
            if (permit.plotIds[i] == plotId) return i;
        }
        revert PlotNotInPermit(permitId, plotId);
    }
}
