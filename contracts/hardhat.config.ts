import { defineConfig } from "hardhat/config";
import hardhatToolboxMochaEthers from "@nomicfoundation/hardhat-toolbox-mocha-ethers";

export default defineConfig({
  plugins: [hardhatToolboxMochaEthers],
  solidity: {
    version: "0.8.28",
    settings: {
      optimizer: { enabled: true, runs: 200 },
      // BatchToken structs/arrays can hit "stack too deep" without the IR pipeline.
      viaIR: true,
    },
  },
  networks: {
    // Started by `npx hardhat node` (or `python dev.py`); the backend talks to it.
    localhost: { type: "http", chainType: "l1", url: "http://127.0.0.1:8545" },
  },
});
