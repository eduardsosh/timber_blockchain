# Our entry for the course "stack" document

The course requires each group to contribute to the shared stack document (tools at layer 1,
layer 2 and layer 3, following the format of previous entries). Paste the table below into it;
fill in "Pros and cons" after development (Friday).

| | |
|---|---|
| **Project** | Tracing Timber on the Blockchain: A Solution for EUDR |
| **Team** | Group 11 (anonymised) |
| **What technology stack was chosen** | **Layer 1 (ledger):** local Hardhat network (EVM) for development; Hyperledger Besu (permissioned EVM, QBFT) argued as the production network, one node per company. **Layer 2:** none — a permissioned network has no fees or congestion at this scale. **Layer 3 (application):** Solidity smart contracts with OpenZeppelin (AccessControl, ERC-721 — one token per batch of wood); Python FastAPI backend with web3.py; server-rendered UI with Jinja2 + HTMX; mocked State Forest Service and satellite-check oracles. |
| **Justifications for the choices made** | Permissioned chain because participants are known, licensed companies that want privacy and no fees (trade-off in the trilemma). EVM/Solidity for its documentation and tooling; Besu runs the same contracts permissioned, avoiding Hyperledger Fabric's setup cost that earlier teams reported. Hardhat because Truffle/Ganache are discontinued. Python backend and HTMX instead of React to keep one easy toolchain on Linux and Windows. Only document hashes on-chain to keep commercial data private. Details: `docs/decisions/` in our repository. |
| **Pros and cons / Easy vs hard** | *(fill in after development)* |
| **Useful resources** | Hardhat 3 docs (hardhat.org/docs); OpenZeppelin Contracts 5 (docs.openzeppelin.com/contracts/5.x); web3.py (web3py.readthedocs.io); HTMX (htmx.org); Hyperledger Besu permissioning (besu.hyperledger.org); EUDR text (Regulation (EU) 2023/1115) and Latvian felling rules (MK noteikumi Nr. 935, likumi.lv). |
| **Demo website** | — (runs locally: `python dev.py`) |
| **Project repository** | https://github.com/eduardsosh/timber_blockchain |
