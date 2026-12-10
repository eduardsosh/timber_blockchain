import { expect } from "chai";
import { network } from "hardhat";

// Example scenario numbers from AGENTS.md. Volumes in litres.

const { ethers, networkHelpers } = await network.create();

const role = (name: string) => ethers.id(name);
const HARVESTER = role("HARVESTER");
const HAULIER = role("HAULIER");
const SAWMILL = role("SAWMILL");
const EXPORTER = role("EXPORTER");
const DOC = ethers.id("delivery note");
const m3 = (x: number) => BigInt(Math.round(x * 1000));

const [PLOT_A, PLOT_B, PLOT_C, PLOT_D] = [1n, 2n, 3n, 4n];

async function deploy() {
  const [admin, harvester, haulier, sawmill, exporter, outsider, harvester2] = await ethers.getSigners();
  const registry = await ethers.deployContract("MockTimberRegistry");
  const token = await ethers.deployContract("BatchToken", [await registry.getAddress()]);
  await registry.setBatchToken(await token.getAddress());

  await registry.setParticipant(harvester.address, HARVESTER, "MežaCirte SIA");
  await registry.setParticipant(harvester2.address, HARVESTER, "Other harvester");
  await registry.setParticipant(haulier.address, HAULIER, "KokVedējs SIA");
  await registry.setParticipant(sawmill.address, SAWMILL, "Zāģētava Vidzeme SIA");
  await registry.setParticipant(exporter.address, EXPORTER, "Baltic Timber Export SIA");
  for (const p of [PLOT_A, PLOT_B, PLOT_C, PLOT_D]) await registry.setPlotCompliant(p, true);

  const validUntil = (await networkHelpers.time.latest()) + 365 * 24 * 3600;
  // permit 1 = P-0815 (A, B), permit 2 = P-0932 (C, D)
  await registry.addPermit(harvester.address, [PLOT_A, PLOT_B], [m3(20), m3(15)], validUntil);
  await registry.addPermit(harvester.address, [PLOT_C, PLOT_D], [m3(18), m3(16)], validUntil);

  return { registry, token, admin, harvester, haulier, sawmill, exporter, outsider, harvester2, validUntil };
}

type Ctx = Awaited<ReturnType<typeof deploy>>;

// L-17 (id 1) and L-22 (id 2), held by the sawmill.
async function logsAtSawmill(c: Ctx) {
  await c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(17), m3(13)], "spruce logs", DOC);
  await c.token.connect(c.harvester).mintFromPermit(2, [PLOT_C, PLOT_D], [m3(16), m3(14)], "pine logs", DOC);
  for (const id of [1, 2]) {
    await c.token.connect(c.harvester).offer(id, c.sawmill.address);
    await c.token.connect(c.sawmill).accept(id);
  }
}

describe("BatchToken", function () {
  let c: Ctx;
  beforeEach(async function () {
    c = await networkHelpers.loadFixture(deploy);
  });

  describe("deployment", function () {
    it("is the 'Timber Batch' (TMB) ERC-721 wired to the registry", async function () {
      expect(await c.token.name()).to.equal("Timber Batch");
      expect(await c.token.symbol()).to.equal("TMB");
      expect(await c.token.registry()).to.equal(await c.registry.getAddress());
      expect(await c.token.supportsInterface("0x80ac58cd")).to.equal(true); // IERC721
      expect(await c.token.batchCount()).to.equal(0n);
    });
  });

  describe("mintFromPermit", function () {
    const mintL17 = (ctx: Ctx) =>
      ctx.token.connect(ctx.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(17), m3(13)], "spruce logs", DOC);

    it("mints a log batch: volume = Σ per-plot volumes, origin plots = plotIds, held by harvester", async function () {
      await expect(mintL17(c))
        .to.emit(c.token, "BatchMinted")
        .withArgs(1n, 1n, c.harvester.address, m3(30))
        .and.to.emit(c.token, "Transfer")
        .withArgs(ethers.ZeroAddress, c.harvester.address, 1n);
      const b = await c.token.getBatch(1);
      expect(b.species).to.equal("spruce logs");
      expect(b.volume).to.equal(m3(30));
      expect(b.parents).to.deep.equal([]);
      expect(b.originPlots).to.deep.equal([PLOT_A, PLOT_B]);
      expect(b.permitId).to.equal(1n);
      expect(b.status).to.equal(0n); // Active
      expect(b.docHash).to.equal(DOC);
      expect(await c.token.ownerOf(1)).to.equal(c.harvester.address);
      expect(await c.token.batchCount()).to.equal(1n);
    });

    it("uses up the planned volume per plot in the registry (ADR-0009)", async function () {
      await mintL17(c);
      expect(await c.registry.remainingVolume(1, PLOT_A)).to.equal(m3(3));
      expect(await c.registry.remainingVolume(1, PLOT_B)).to.equal(m3(2));
    });

    it("reverts PermitVolumeExceeded when a plot's remaining planned volume is exceeded, consuming nothing", async function () {
      await mintL17(c);
      await expect(
        c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(1), m3(3)], "spruce logs", DOC),
      )
        .to.be.revertedWithCustomError(c.registry, "PermitVolumeExceeded")
        .withArgs(1n, PLOT_B, m3(3), m3(2));
      expect(await c.registry.remainingVolume(1, PLOT_A)).to.equal(m3(3));
      expect(await c.token.batchCount()).to.equal(1n);
    });

    it("reverts AccessControlUnauthorizedAccount for a non-harvester", async function () {
      await expect(
        c.token.connect(c.sawmill).mintFromPermit(1, [PLOT_A], [m3(1)], "spruce logs", DOC),
      )
        .to.be.revertedWithCustomError(c.token, "AccessControlUnauthorizedAccount")
        .withArgs(c.sawmill.address, HARVESTER);
    });

    it("reverts EmptyPlotList", async function () {
      await expect(c.token.connect(c.harvester).mintFromPermit(1, [], [], "x", DOC)).to.be.revertedWithCustomError(
        c.token,
        "EmptyPlotList",
      );
    });

    it("reverts LengthMismatch", async function () {
      await expect(
        c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(1)], "x", DOC),
      ).to.be.revertedWithCustomError(c.token, "LengthMismatch");
    });

    it("reverts InvalidVolume for a zero volume", async function () {
      await expect(
        c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(1), 0n], "x", DOC),
      ).to.be.revertedWithCustomError(c.token, "InvalidVolume");
    });

    it("reverts UnknownPermit", async function () {
      await expect(c.token.connect(c.harvester).mintFromPermit(99, [PLOT_A], [m3(1)], "x", DOC))
        .to.be.revertedWithCustomError(c.registry, "UnknownPermit")
        .withArgs(99n);
    });

    it("reverts NotPermitHolder for another harvester", async function () {
      await expect(c.token.connect(c.harvester2).mintFromPermit(1, [PLOT_A], [m3(1)], "x", DOC))
        .to.be.revertedWithCustomError(c.token, "NotPermitHolder")
        .withArgs(1n, c.harvester2.address);
    });

    it("reverts PermitInvalid once the permit has expired", async function () {
      await networkHelpers.time.increaseTo(c.validUntil + 1);
      await expect(c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A], [m3(1)], "x", DOC))
        .to.be.revertedWithCustomError(c.token, "PermitInvalid")
        .withArgs(1n);
    });

    it("reverts DuplicatePlot", async function () {
      await expect(c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_A], [m3(1), m3(1)], "x", DOC))
        .to.be.revertedWithCustomError(c.token, "DuplicatePlot")
        .withArgs(PLOT_A);
    });

    it("reverts PlotNotInPermit for a plot of another permit", async function () {
      await expect(c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_C], [m3(1), m3(1)], "x", DOC))
        .to.be.revertedWithCustomError(c.token, "PlotNotInPermit")
        .withArgs(1n, PLOT_C);
    });

    it("reverts PlotNotCompliant when a plot fails the deforestation check", async function () {
      await c.registry.setPlotCompliant(PLOT_B, false);
      await expect(c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(1), m3(1)], "x", DOC))
        .to.be.revertedWithCustomError(c.token, "PlotNotCompliant")
        .withArgs(PLOT_B);
    });

    it("only BatchToken may consume permit volume (OnlyBatchToken in the registry)", async function () {
      await expect(c.registry.connect(c.harvester).consumePermitVolume(1, [PLOT_A], [m3(1)])).to.be.revertedWithCustomError(
        c.registry,
        "OnlyBatchToken",
      );
    });
  });

  describe("custody: offer / cancelOffer / accept", function () {
    beforeEach(async function () {
      await c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(17), m3(13)], "spruce logs", DOC);
    });

    it("moves the token only after the recipient accepts", async function () {
      await expect(c.token.connect(c.harvester).offer(1, c.haulier.address))
        .to.emit(c.token, "TransferOffered")
        .withArgs(1n, c.harvester.address, c.haulier.address);
      expect(await c.token.pendingOffer(1)).to.equal(c.haulier.address);
      expect(await c.token.ownerOf(1)).to.equal(c.harvester.address);

      await expect(c.token.connect(c.haulier).accept(1))
        .to.emit(c.token, "TransferAccepted")
        .withArgs(1n, c.harvester.address, c.haulier.address)
        .and.to.emit(c.token, "Transfer")
        .withArgs(c.harvester.address, c.haulier.address, 1n);
      expect(await c.token.ownerOf(1)).to.equal(c.haulier.address);
      expect(await c.token.pendingOffer(1)).to.equal(ethers.ZeroAddress);
    });

    it("a new offer replaces the old one", async function () {
      await c.token.connect(c.harvester).offer(1, c.haulier.address);
      await c.token.connect(c.harvester).offer(1, c.sawmill.address);
      expect(await c.token.pendingOffer(1)).to.equal(c.sawmill.address);
      await expect(c.token.connect(c.haulier).accept(1)).to.be.revertedWithCustomError(c.token, "NotOfferRecipient");
    });

    it("holder can cancel an offer", async function () {
      await c.token.connect(c.harvester).offer(1, c.haulier.address);
      await expect(c.token.connect(c.harvester).cancelOffer(1)).to.emit(c.token, "OfferCancelled").withArgs(1n);
      expect(await c.token.pendingOffer(1)).to.equal(ethers.ZeroAddress);
      await expect(c.token.connect(c.haulier).accept(1)).to.be.revertedWithCustomError(c.token, "NoOffer");
    });

    it("reverts NotHolder when a non-holder offers or cancels", async function () {
      await expect(c.token.connect(c.haulier).offer(1, c.sawmill.address))
        .to.be.revertedWithCustomError(c.token, "NotHolder")
        .withArgs(1n, c.haulier.address);
      await c.token.connect(c.harvester).offer(1, c.haulier.address);
      await expect(c.token.connect(c.haulier).cancelOffer(1))
        .to.be.revertedWithCustomError(c.token, "NotHolder")
        .withArgs(1n, c.haulier.address);
    });

    it("reverts SelfOffer", async function () {
      await expect(c.token.connect(c.harvester).offer(1, c.harvester.address)).to.be.revertedWithCustomError(
        c.token,
        "SelfOffer",
      );
    });

    it("reverts UnknownParticipant for an unregistered recipient", async function () {
      await expect(c.token.connect(c.harvester).offer(1, c.outsider.address))
        .to.be.revertedWithCustomError(c.token, "UnknownParticipant")
        .withArgs(c.outsider.address);
    });

    it("reverts NoOffer on cancel or accept without an offer", async function () {
      await expect(c.token.connect(c.harvester).cancelOffer(1)).to.be.revertedWithCustomError(c.token, "NoOffer").withArgs(1n);
      await expect(c.token.connect(c.haulier).accept(1)).to.be.revertedWithCustomError(c.token, "NoOffer").withArgs(1n);
    });

    it("reverts NotOfferRecipient when someone else accepts", async function () {
      await c.token.connect(c.harvester).offer(1, c.haulier.address);
      await expect(c.token.connect(c.sawmill).accept(1))
        .to.be.revertedWithCustomError(c.token, "NotOfferRecipient")
        .withArgs(1n, c.sawmill.address);
    });

    it("reverts UnknownBatch for a token that does not exist", async function () {
      await expect(c.token.connect(c.harvester).offer(9, c.haulier.address))
        .to.be.revertedWithCustomError(c.token, "UnknownBatch")
        .withArgs(9n);
      await expect(c.token.connect(c.haulier).accept(9)).to.be.revertedWithCustomError(c.token, "UnknownBatch");
      await expect(c.token.getBatch(0)).to.be.revertedWithCustomError(c.token, "UnknownBatch").withArgs(0n);
      await expect(c.token.isEudrReady(9)).to.be.revertedWithCustomError(c.token, "UnknownBatch");
    });

    it("standard ERC-721 transfers and approvals revert DirectTransferDisabled", async function () {
      const t = c.token.connect(c.harvester);
      const h = c.harvester.address;
      const to = c.haulier.address;
      await expect(t.transferFrom(h, to, 1)).to.be.revertedWithCustomError(c.token, "DirectTransferDisabled");
      await expect(t["safeTransferFrom(address,address,uint256)"](h, to, 1)).to.be.revertedWithCustomError(
        c.token,
        "DirectTransferDisabled",
      );
      await expect(t["safeTransferFrom(address,address,uint256,bytes)"](h, to, 1, "0x")).to.be.revertedWithCustomError(
        c.token,
        "DirectTransferDisabled",
      );
      await expect(t.approve(to, 1)).to.be.revertedWithCustomError(c.token, "DirectTransferDisabled");
      await expect(t.setApprovalForAll(to, true)).to.be.revertedWithCustomError(c.token, "DirectTransferDisabled");
      expect(await c.token.ownerOf(1)).to.equal(h);
    });
  });

  describe("transform", function () {
    beforeEach(async function () {
      await logsAtSawmill(c);
    });

    it("merges/saws L-17 + L-22 into S-45: parents recorded, origin plots unioned, inputs retired", async function () {
      const tx = c.token.connect(c.sawmill).transform([1, 2], [{ species: "sawn boards", volume: m3(33) }], DOC);
      await expect(tx).to.emit(c.token, "BatchTransformed").withArgs([1n, 2n], [3n], c.sawmill.address, DOC);
      const s45 = await c.token.getBatch(3);
      expect(s45.species).to.equal("sawn boards");
      expect(s45.volume).to.equal(m3(33));
      expect(s45.parents).to.deep.equal([1n, 2n]);
      expect(s45.originPlots).to.deep.equal([PLOT_A, PLOT_B, PLOT_C, PLOT_D]);
      expect(s45.permitId).to.equal(0n);
      expect(s45.docHash).to.equal(DOC);
      expect(await c.token.ownerOf(3)).to.equal(c.sawmill.address);
      for (const id of [1, 2]) expect((await c.token.getBatch(id)).status).to.equal(1n); // Retired
    });

    it("splits S-45 into E-1 + E-2, which keep all origin plots and are EUDR-ready", async function () {
      await c.token.connect(c.sawmill).transform([1, 2], [{ species: "sawn boards", volume: m3(33) }], DOC);
      await c.token.connect(c.sawmill).transform(
        [3],
        [
          { species: "sawn boards", volume: m3(20) },
          { species: "sawn boards", volume: m3(13) },
        ],
        DOC,
      );
      for (const id of [4, 5]) {
        const b = await c.token.getBatch(id);
        expect(b.parents).to.deep.equal([3n]);
        expect(b.originPlots).to.deep.equal([PLOT_A, PLOT_B, PLOT_C, PLOT_D]);
        expect(await c.token.isEudrReady(id)).to.equal(true);
        await c.token.connect(c.sawmill).offer(id, c.exporter.address);
        await c.token.connect(c.exporter).accept(id);
        expect(await c.token.ownerOf(id)).to.equal(c.exporter.address);
      }
      expect(await c.token.isEudrReady(3)).to.equal(false); // retired
      expect(await c.token.batchCount()).to.equal(5n);
    });

    it("deduplicates origin plots shared by several inputs", async function () {
      await c.token.connect(c.harvester).mintFromPermit(1, [PLOT_B, PLOT_A], [m3(1), m3(1)], "spruce logs", DOC);
      await c.token.connect(c.harvester).offer(3, c.sawmill.address);
      await c.token.connect(c.sawmill).accept(3);
      await c.token.connect(c.sawmill).transform([1, 3, 2], [{ species: "mixed", volume: m3(60) }], DOC);
      expect((await c.token.getBatch(4)).originPlots).to.deep.equal([PLOT_A, PLOT_B, PLOT_C, PLOT_D]);
    });

    it("allows output < input (sawdust/waste) but reverts VolumeNotConserved when output > input", async function () {
      await expect(c.token.connect(c.sawmill).transform([1], [{ species: "boards", volume: m3(30) + 1n }], DOC))
        .to.be.revertedWithCustomError(c.token, "VolumeNotConserved")
        .withArgs(m3(30), m3(30) + 1n);
      await expect(c.token.connect(c.sawmill).transform([1], [{ species: "boards", volume: m3(10) }], DOC)).to.emit(
        c.token,
        "BatchTransformed",
      );
    });

    it("reverts AccessControlUnauthorizedAccount for a non-sawmill", async function () {
      await c.token.connect(c.sawmill).offer(1, c.haulier.address);
      await c.token.connect(c.haulier).accept(1);
      await expect(c.token.connect(c.haulier).transform([1], [{ species: "x", volume: 1n }], DOC))
        .to.be.revertedWithCustomError(c.token, "AccessControlUnauthorizedAccount")
        .withArgs(c.haulier.address, SAWMILL);
    });

    it("reverts EmptyInputs and EmptyOutputs", async function () {
      await expect(c.token.connect(c.sawmill).transform([], [{ species: "x", volume: 1n }], DOC)).to.be.revertedWithCustomError(
        c.token,
        "EmptyInputs",
      );
      await expect(c.token.connect(c.sawmill).transform([1], [], DOC)).to.be.revertedWithCustomError(c.token, "EmptyOutputs");
    });

    it("reverts NotHolder for an input the sawmill does not hold", async function () {
      await c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A], [m3(1)], "spruce logs", DOC);
      await expect(c.token.connect(c.sawmill).transform([1, 3], [{ species: "x", volume: 1n }], DOC))
        .to.be.revertedWithCustomError(c.token, "NotHolder")
        .withArgs(3n, c.sawmill.address);
    });

    it("reverts DuplicateInput", async function () {
      await expect(c.token.connect(c.sawmill).transform([1, 1], [{ species: "x", volume: 1n }], DOC))
        .to.be.revertedWithCustomError(c.token, "DuplicateInput")
        .withArgs(1n);
    });

    it("reverts InvalidVolume for a zero-volume output", async function () {
      await expect(
        c.token.connect(c.sawmill).transform(
          [1],
          [
            { species: "x", volume: 1n },
            { species: "y", volume: 0n },
          ],
          DOC,
        ),
      ).to.be.revertedWithCustomError(c.token, "InvalidVolume");
    });

    it("retired batches cannot be transformed again or offered (BatchRetired)", async function () {
      await c.token.connect(c.sawmill).transform([1], [{ species: "boards", volume: m3(30) }], DOC);
      await expect(c.token.connect(c.sawmill).transform([1], [{ species: "x", volume: 1n }], DOC))
        .to.be.revertedWithCustomError(c.token, "BatchRetired")
        .withArgs(1n);
      await expect(c.token.connect(c.sawmill).offer(1, c.exporter.address))
        .to.be.revertedWithCustomError(c.token, "BatchRetired")
        .withArgs(1n);
    });

    it("clears pending offers on consumed inputs", async function () {
      await c.token.connect(c.sawmill).offer(1, c.exporter.address);
      await c.token.connect(c.sawmill).transform([1], [{ species: "boards", volume: m3(30) }], DOC);
      expect(await c.token.pendingOffer(1)).to.equal(ethers.ZeroAddress);
      await expect(c.token.connect(c.exporter).accept(1)).to.be.revertedWithCustomError(c.token, "NoOffer");
    });
  });

  describe("isEudrReady", function () {
    beforeEach(async function () {
      await c.token.connect(c.harvester).mintFromPermit(1, [PLOT_A, PLOT_B], [m3(17), m3(13)], "spruce logs", DOC);
    });

    it("is true when every origin plot is compliant", async function () {
      expect(await c.token.isEudrReady(1)).to.equal(true);
    });

    it("turns false if any origin plot later becomes non-compliant (e.g. a failed re-check)", async function () {
      await c.registry.setPlotCompliant(PLOT_B, false);
      expect(await c.token.isEudrReady(1)).to.equal(false);
    });

    it("is inherited through transforms: one bad origin plot taints every descendant", async function () {
      await c.token.connect(c.harvester).offer(1, c.sawmill.address);
      await c.token.connect(c.sawmill).accept(1);
      await c.token.connect(c.sawmill).transform([1], [{ species: "boards", volume: m3(20) }], DOC);
      expect(await c.token.isEudrReady(2)).to.equal(true);
      await c.registry.setPlotCompliant(PLOT_A, false);
      expect(await c.token.isEudrReady(2)).to.equal(false);
    });
  });
});
