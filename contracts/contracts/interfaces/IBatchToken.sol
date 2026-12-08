// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title Timber batches as ERC-721 tokens with two-step custody and volume-conserving transforms.
/// @notice Interface agreed in docs/contract-spec.md. Implemented by BatchToken.sol (WP2).
/// @dev Standard ERC-721 transfer/approve functions must revert with DirectTransferDisabled.
///      Volumes are litres (1 m3 = 1000).
interface IBatchToken {
    enum Status {
        Active,
        Retired
    }

    struct Batch {
        string species; // "spruce logs", "sawn boards", ...
        uint256 volume; // litres
        uint256[] parents; // empty for log batches
        uint256[] originPlots; // deduplicated union of the parents' origin plots
        uint256 permitId; // 0 unless minted from a permit
        Status status;
        bytes32 docHash; // delivery note / sawing report
    }

    struct Output {
        string species;
        uint256 volume;
    }

    // ---- errors ----
    error UnknownBatch(uint256 tokenId);
    error NotPermitHolder(uint256 permitId, address account);
    error PermitInvalid(uint256 permitId);
    error PlotNotInPermit(uint256 permitId, uint256 plotId);
    error PlotNotCompliant(uint256 plotId);
    error InvalidVolume();
    error EmptyPlotList();
    error LengthMismatch();
    error DuplicatePlot(uint256 plotId);
    error BatchRetired(uint256 tokenId);
    error NotHolder(uint256 tokenId, address account);
    error UnknownParticipant(address account);
    error SelfOffer();
    error NoOffer(uint256 tokenId);
    error NotOfferRecipient(uint256 tokenId, address account);
    error EmptyInputs();
    error EmptyOutputs();
    error DuplicateInput(uint256 tokenId);
    error VolumeNotConserved(uint256 inputVolume, uint256 outputVolume);
    error DirectTransferDisabled();

    // ---- events ----
    event BatchMinted(uint256 indexed tokenId, uint256 indexed permitId, address indexed holder, uint256 volume);
    event TransferOffered(uint256 indexed tokenId, address indexed from, address indexed to);
    event OfferCancelled(uint256 indexed tokenId);
    event TransferAccepted(uint256 indexed tokenId, address indexed from, address indexed to);
    event BatchTransformed(uint256[] inputIds, uint256[] outputIds, address indexed processor, bytes32 docHash);

    // ---- harvester ----
    /// @notice Create a log batch (one truckload) from a valid permit. HARVESTER only.
    /// @dev volumes[i] litres come from plotIds[i]; each must fit that plot's remaining planned
    ///      volume. Batch volume = sum(volumes); originPlots = plotIds.
    function mintFromPermit(
        uint256 permitId,
        uint256[] calldata plotIds,
        uint256[] calldata volumes,
        string calldata species,
        bytes32 docHash
    ) external returns (uint256 tokenId);

    // ---- custody ----
    /// @notice Holder offers the batch to a registered participant. Replaces an existing offer.
    function offer(uint256 tokenId, address to) external;

    /// @notice Holder withdraws a pending offer.
    function cancelOffer(uint256 tokenId) external;

    /// @notice Offered recipient accepts; the token moves to them.
    function accept(uint256 tokenId) external;

    // ---- sawmill ----
    /// @notice Consume input batches and create outputs (merge, saw, split). SAWMILL only.
    /// @dev sum(outputs.volume) <= sum(inputs.volume); inputs retired; outputs inherit origin plots.
    function transform(
        uint256[] calldata inputIds,
        Output[] calldata outputs,
        bytes32 docHash
    ) external returns (uint256[] memory outputIds);

    // ---- views ----
    function getBatch(uint256 tokenId) external view returns (Batch memory);
    function batchCount() external view returns (uint256);
    /// @notice Pending recipient, or address(0).
    function pendingOffer(uint256 tokenId) external view returns (address);
    /// @notice Active AND every origin plot is compliant in the registry.
    function isEudrReady(uint256 tokenId) external view returns (bool);
}
