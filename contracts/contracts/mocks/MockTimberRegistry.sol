// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {ITimberRegistry} from "../interfaces/ITimberRegistry.sol";

/// @title Test-only TimberRegistry stand-in for BatchToken tests. State is set directly.
contract MockTimberRegistry is ITimberRegistry {
    mapping(address => Participant) private _participants;
    mapping(uint256 => bool) public plotCompliant;
    mapping(uint256 => Permit) private _permits;
    uint256 private _permitCount;
    address public batchToken;

    // --- test setters ---
    function setParticipant(address account, bytes32 role, string calldata name) external {
        _participants[account] = Participant(name, role);
    }

    function setPlotCompliant(uint256 plotId, bool compliant) external {
        plotCompliant[plotId] = compliant;
    }

    function addPermit(
        address harvester,
        uint256[] calldata plotIds,
        uint256[] calldata plannedVolumes,
        uint64 validUntil
    ) external returns (uint256 permitId) {
        permitId = ++_permitCount;
        Permit storage p = _permits[permitId];
        p.harvester = harvester;
        p.plotIds = plotIds;
        p.plannedVolumes = plannedVolumes;
        p.usedVolumes = new uint256[](plotIds.length);
        p.validUntil = validUntil;
    }

    function setBatchToken(address batchToken_) external {
        batchToken = batchToken_;
    }

    // --- BatchToken hook ---
    function consumePermitVolume(
        uint256 permitId,
        uint256[] calldata plotIds,
        uint256[] calldata volumes
    ) external {
        if (msg.sender != batchToken) revert OnlyBatchToken();
        Permit storage p = _permit(permitId);
        for (uint256 i = 0; i < plotIds.length; i++) {
            uint256 j = _index(p, permitId, plotIds[i]);
            uint256 remaining = p.plannedVolumes[j] - p.usedVolumes[j];
            if (volumes[i] > remaining) {
                revert PermitVolumeExceeded(permitId, plotIds[i], volumes[i], remaining);
            }
            p.usedVolumes[j] += volumes[i];
        }
    }

    // --- views ---
    function participant(address account) external view returns (Participant memory) {
        return _participants[account];
    }

    function getPermit(uint256 permitId) external view returns (Permit memory) {
        return _permit(permitId);
    }

    function permitCount() external view returns (uint256) {
        return _permitCount;
    }

    function permitCoversPlot(uint256 permitId, uint256 plotId) public view returns (bool) {
        Permit storage p = _permit(permitId);
        for (uint256 i = 0; i < p.plotIds.length; i++) {
            if (p.plotIds[i] == plotId) return true;
        }
        return false;
    }

    function remainingVolume(uint256 permitId, uint256 plotId) external view returns (uint256) {
        Permit storage p = _permit(permitId);
        uint256 j = _index(p, permitId, plotId);
        return p.plannedVolumes[j] - p.usedVolumes[j];
    }

    function isPermitValid(uint256 permitId) external view returns (bool) {
        return permitId != 0 && permitId <= _permitCount && block.timestamp <= _permits[permitId].validUntil;
    }

    function isPlotCompliant(uint256 plotId) external view returns (bool) {
        return plotCompliant[plotId];
    }

    // --- not needed by BatchToken ---
    function registerParticipant(address, bytes32, string calldata) external pure {
        revert("MockTimberRegistry: not implemented");
    }

    function registerPlot(bytes32, string calldata) external pure returns (uint256) {
        revert("MockTimberRegistry: not implemented");
    }

    function recordCheck(uint256, bool, bytes32) external pure {
        revert("MockTimberRegistry: not implemented");
    }

    function recordPermit(
        address,
        uint256[] calldata,
        uint256[] calldata,
        uint64,
        bytes32
    ) external pure returns (uint256) {
        revert("MockTimberRegistry: not implemented");
    }

    function getPlot(uint256) external pure returns (Plot memory) {
        revert("MockTimberRegistry: not implemented");
    }

    function plotCount() external pure returns (uint256) {
        return 0;
    }

    function latestPermitOf(uint256) external pure returns (uint256) {
        return 0;
    }

    // --- internals ---
    function _permit(uint256 permitId) private view returns (Permit storage) {
        if (permitId == 0 || permitId > _permitCount) revert UnknownPermit(permitId);
        return _permits[permitId];
    }

    function _index(Permit storage p, uint256 permitId, uint256 plotId) private view returns (uint256) {
        for (uint256 i = 0; i < p.plotIds.length; i++) {
            if (p.plotIds[i] == plotId) return i;
        }
        revert PlotNotInPermit(permitId, plotId);
    }
}
