import { expect } from "chai";
import { network } from "hardhat";

// Placeholder so `npx hardhat test` has something to run until WP1/WP2 add real tests.
// WP1: add test/TimberRegistry.ts. WP2: add test/BatchToken.ts (use contracts/mocks/MockTimberRegistry.sol).
describe("project setup", function () {
  it("connects to the in-process Hardhat network", async function () {
    const { ethers } = await network.create();
    const signers = await ethers.getSigners();
    expect(signers.length).to.be.greaterThanOrEqual(8);
  });
});
