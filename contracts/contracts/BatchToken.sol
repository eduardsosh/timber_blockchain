// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

import {ERC721} from "@openzeppelin/contracts/token/ERC721/ERC721.sol";
import {IAccessControl} from "@openzeppelin/contracts/access/IAccessControl.sol";

import {IBatchToken} from "./interfaces/IBatchToken.sol";
import {ITimberRegistry} from "./interfaces/ITimberRegistry.sol";
import {Roles} from "./interfaces/Roles.sol";

/// @title One ERC-721 token per timber batch (ADR-0008). Rules: docs/contract-spec.md.
/// @dev Roles are read from TimberRegistry. Retired tokens are kept (not burned) for tracing.
contract BatchToken is ERC721, IBatchToken {
    ITimberRegistry public immutable registry;

    mapping(uint256 => Batch) private _batches;
    mapping(uint256 => address) private _offers;
    uint256 private _batchCount;

    constructor(address registry_) ERC721("Timber Batch", "TMB") {
        registry = ITimberRegistry(registry_);
    }

    // --- harvester ---

    function mintFromPermit(
        uint256 permitId,
        uint256[] calldata plotIds,
        uint256[] calldata volumes,
        string calldata species,
        bytes32 docHash
    ) external returns (uint256 tokenId) {
        _requireRole(Roles.HARVESTER);
        if (plotIds.length == 0) revert EmptyPlotList();
        if (plotIds.length != volumes.length) revert LengthMismatch();
        uint256 volume = 0;
        for (uint256 i = 0; i < volumes.length; i++) {
            if (volumes[i] == 0) revert InvalidVolume();
            volume += volumes[i];
        }

        ITimberRegistry.Permit memory permit = registry.getPermit(permitId);
        if (permit.harvester != msg.sender) revert NotPermitHolder(permitId, msg.sender);
        if (!registry.isPermitValid(permitId)) revert PermitInvalid(permitId);
        _requireDistinctPlots(plotIds);
        for (uint256 i = 0; i < plotIds.length; i++) {
            if (!_contains(permit.plotIds, plotIds[i])) revert PlotNotInPermit(permitId, plotIds[i]);
            if (!registry.isPlotCompliant(plotIds[i])) revert PlotNotCompliant(plotIds[i]);
        }
        // ADR-0009
        registry.consumePermitVolume(permitId, plotIds, volumes);

        tokenId = ++_batchCount;
        Batch storage b = _batches[tokenId];
        b.species = species;
        b.volume = volume;
        b.originPlots = plotIds;
        b.permitId = permitId;
        b.docHash = docHash;
        _mint(msg.sender, tokenId);
        emit BatchMinted(tokenId, permitId, msg.sender, volume);
    }

    // --- custody ---

    function offer(uint256 tokenId, address to) external {
        Batch storage b = _requireHolder(tokenId);
        if (b.status != Status.Active) revert BatchRetired(tokenId);
        if (to == msg.sender) revert SelfOffer();
        if (registry.participant(to).role == bytes32(0)) revert UnknownParticipant(to);
        _offers[tokenId] = to;
        emit TransferOffered(tokenId, msg.sender, to);
    }

    function cancelOffer(uint256 tokenId) external {
        _requireHolder(tokenId);
        if (_offers[tokenId] == address(0)) revert NoOffer(tokenId);
        delete _offers[tokenId];
        emit OfferCancelled(tokenId);
    }

    function accept(uint256 tokenId) external {
        _requireBatch(tokenId);
        address to = _offers[tokenId];
        if (to == address(0)) revert NoOffer(tokenId);
        if (to != msg.sender) revert NotOfferRecipient(tokenId, msg.sender);
        delete _offers[tokenId];
        address from = _update(to, tokenId, address(0));
        emit TransferAccepted(tokenId, from, to);
    }

    // --- sawmill ---

    function transform(
        uint256[] calldata inputIds,
        Output[] calldata outputs,
        bytes32 docHash
    ) external returns (uint256[] memory outputIds) {
        _requireRole(Roles.SAWMILL);
        if (inputIds.length == 0) revert EmptyInputs();
        if (outputs.length == 0) revert EmptyOutputs();

        uint256 volumeIn = 0;
        uint256 maxOrigins = 0;
        for (uint256 i = 0; i < inputIds.length; i++) {
            for (uint256 j = 0; j < i; j++) {
                if (inputIds[j] == inputIds[i]) revert DuplicateInput(inputIds[i]);
            }
            Batch storage b = _requireHolder(inputIds[i]);
            if (b.status != Status.Active) revert BatchRetired(inputIds[i]);
            volumeIn += b.volume;
            maxOrigins += b.originPlots.length;
        }

        uint256 volumeOut = 0;
        for (uint256 i = 0; i < outputs.length; i++) {
            if (outputs[i].volume == 0) revert InvalidVolume();
            volumeOut += outputs[i].volume;
        }
        if (volumeOut > volumeIn) revert VolumeNotConserved(volumeIn, volumeOut);

        uint256[] memory origins = _originUnion(inputIds, maxOrigins);
        for (uint256 i = 0; i < inputIds.length; i++) {
            _batches[inputIds[i]].status = Status.Retired;
            delete _offers[inputIds[i]];
        }

        outputIds = new uint256[](outputs.length);
        for (uint256 i = 0; i < outputs.length; i++) {
            uint256 id = ++_batchCount;
            Batch storage b = _batches[id];
            b.species = outputs[i].species;
            b.volume = outputs[i].volume;
            b.parents = inputIds;
            b.originPlots = origins;
            b.docHash = docHash;
            _mint(msg.sender, id);
            outputIds[i] = id;
        }
        emit BatchTransformed(inputIds, outputIds, msg.sender, docHash);
    }

    // --- views ---

    function getBatch(uint256 tokenId) external view returns (Batch memory) {
        return _requireBatch(tokenId);
    }

    function batchCount() external view returns (uint256) {
        return _batchCount;
    }

    function pendingOffer(uint256 tokenId) external view returns (address) {
        return _offers[tokenId];
    }

    function isEudrReady(uint256 tokenId) external view returns (bool) {
        Batch storage b = _requireBatch(tokenId);
        if (b.status != Status.Active) return false;
        for (uint256 i = 0; i < b.originPlots.length; i++) {
            if (!registry.isPlotCompliant(b.originPlots[i])) return false;
        }
        return true;
    }

    // --- ERC-721 transfers disabled ---

    function transferFrom(address, address, uint256) public pure override {
        revert DirectTransferDisabled();
    }

    /// @dev The 3-argument overload forwards here.
    function safeTransferFrom(address, address, uint256, bytes memory) public pure override {
        revert DirectTransferDisabled();
    }

    function approve(address, uint256) public pure override {
        revert DirectTransferDisabled();
    }

    function setApprovalForAll(address, bool) public pure override {
        revert DirectTransferDisabled();
    }

    // --- internals ---

    function _requireRole(bytes32 role) private view {
        if (registry.participant(msg.sender).role != role) {
            revert IAccessControl.AccessControlUnauthorizedAccount(msg.sender, role);
        }
    }

    function _requireBatch(uint256 tokenId) private view returns (Batch storage) {
        if (tokenId == 0 || tokenId > _batchCount) revert UnknownBatch(tokenId);
        return _batches[tokenId];
    }

    function _requireHolder(uint256 tokenId) private view returns (Batch storage b) {
        b = _requireBatch(tokenId);
        if (_ownerOf(tokenId) != msg.sender) revert NotHolder(tokenId, msg.sender);
    }

    function _requireDistinctPlots(uint256[] calldata plotIds) private pure {
        for (uint256 i = 1; i < plotIds.length; i++) {
            for (uint256 j = 0; j < i; j++) {
                if (plotIds[j] == plotIds[i]) revert DuplicatePlot(plotIds[i]);
            }
        }
    }

    function _originUnion(uint256[] calldata inputIds, uint256 maxLen) private view returns (uint256[] memory) {
        uint256[] memory out = new uint256[](maxLen);
        uint256 n = 0;
        for (uint256 i = 0; i < inputIds.length; i++) {
            uint256[] storage plots = _batches[inputIds[i]].originPlots;
            for (uint256 k = 0; k < plots.length; k++) {
                uint256 p = plots[k];
                bool seen = false;
                for (uint256 m = 0; m < n; m++) {
                    if (out[m] == p) {
                        seen = true;
                        break;
                    }
                }
                if (!seen) out[n++] = p;
            }
        }
        assembly {
            mstore(out, n)
        }
        return out;
    }

    function _contains(uint256[] memory xs, uint256 x) private pure returns (bool) {
        for (uint256 i = 0; i < xs.length; i++) {
            if (xs[i] == x) return true;
        }
        return false;
    }
}
