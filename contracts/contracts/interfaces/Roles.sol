// SPDX-License-Identifier: MIT
pragma solidity ^0.8.28;

/// @title Business roles of the timber supply chain (see docs/contract-spec.md).
/// @dev Admin is OpenZeppelin's DEFAULT_ADMIN_ROLE (0x00). An address holds exactly one business role.
library Roles {
    bytes32 internal constant FOREST_OWNER = keccak256("FOREST_OWNER");
    bytes32 internal constant HARVESTER = keccak256("HARVESTER");
    bytes32 internal constant HAULIER = keccak256("HAULIER");
    bytes32 internal constant SAWMILL = keccak256("SAWMILL");
    bytes32 internal constant EXPORTER = keccak256("EXPORTER");
    bytes32 internal constant AUDITOR = keccak256("AUDITOR");
    bytes32 internal constant ORACLE = keccak256("ORACLE");
}
