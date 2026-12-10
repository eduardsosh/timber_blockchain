import { expect } from "chai";
import { network } from "hardhat";

// Smoke test of the project setup. Contract rules are tested in TimberRegistry.ts and BatchToken.ts.
describe("project setup", function () {
  it("connects to the in-process Hardhat network", async function () {
    const { ethers } = await network.create();
    const signers = await ethers.getSigners();
    expect(signers.length).to.be.greaterThanOrEqual(8);
  });
});
