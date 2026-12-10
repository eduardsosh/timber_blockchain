import { expect } from "chai";
import { network } from "hardhat";

const { ethers, networkHelpers } = await network.create();

const role = (name: string) => ethers.id(name);
const ADMIN = ethers.ZeroHash;
const FOREST_OWNER = role("FOREST_OWNER");
const HARVESTER = role("HARVESTER");
const SAWMILL = role("SAWMILL");
const ORACLE = role("ORACLE");
const GEO = ethers.id("polygon");
const EVIDENCE = ethers.id("satellite report");
const DOC = ethers.id("permit document");
const DAY = 24 * 3600;
const m3 = (x: number) => BigInt(Math.round(x * 1000));

async function deploy() {
  const [admin, oracle, forestOwner, harvester, haulier, sawmill, exporter, auditor, outsider, batchTokenStub] =
    await ethers.getSigners();
  const registry = await ethers.deployContract("TimberRegistry");
  const participants = [
    [oracle, ORACLE, "State Forest Service (mock)"],
    [forestOwner, FOREST_OWNER, "Forest owner"],
    [harvester, HARVESTER, "MežaCirte SIA"],
    [sawmill, SAWMILL, "Zāģētava Vidzeme SIA"],
  ] as const;
  for (const [signer, r, name] of participants) await registry.registerParticipant(signer.address, r, name);
  const validUntil = (await networkHelpers.time.latest()) + 30 * DAY;
  return {
    registry, admin, oracle, forestOwner, harvester, haulier, sawmill, exporter, auditor, outsider,
    batchTokenStub, validUntil,
  };
}

type Ctx = Awaited<ReturnType<typeof deploy>>;

describe("TimberRegistry", function () {
  let c: Ctx;
  beforeEach(async function () {
    c = await networkHelpers.loadFixture(deploy);
  });

  const addPlots = async (n: number) => {
    for (let i = 0; i < n; i++) await c.registry.connect(c.forestOwner).registerPlot(GEO, `Plot ${i + 1}`);
  };
  const record = (plots: number[], volumes: bigint[], validUntil = c.validUntil) =>
    c.registry.connect(c.oracle).recordPermit(c.harvester.address, plots, volumes, validUntil, DOC);

  const unauthorized = async (tx: Promise<unknown>, account: string, needed: string) => {
    await expect(tx)
      .to.be.revertedWithCustomError(c.registry, "AccessControlUnauthorizedAccount")
      .withArgs(account, needed);
  };

  describe("registerParticipant", function () {
    it("grants the role, stores the name and emits ParticipantRegistered", async function () {
      await expect(c.registry.registerParticipant(c.haulier.address, role("HAULIER"), "KokVedējs SIA"))
        .to.emit(c.registry, "ParticipantRegistered")
        .withArgs(c.haulier.address, role("HAULIER"), "KokVedējs SIA");
      expect(await c.registry.hasRole(role("HAULIER"), c.haulier.address)).to.equal(true);
    });

    it("reverts AccessControlUnauthorizedAccount for a non-admin", async function () {
      await unauthorized(
        c.registry.connect(c.harvester).registerParticipant(c.outsider.address, HARVESTER, "X"),
        c.harvester.address,
        ADMIN,
      );
    });

    it("reverts AlreadyRegistered, so an address has one business role", async function () {
      await expect(c.registry.registerParticipant(c.harvester.address, SAWMILL, "Again"))
        .to.be.revertedWithCustomError(c.registry, "AlreadyRegistered")
        .withArgs(c.harvester.address);
    });
  });

  describe("participant", function () {
    it("returns name and role", async function () {
      const p = await c.registry.participant(c.harvester.address);
      expect([p.name, p.role]).to.deep.equal(["MežaCirte SIA", HARVESTER]);
    });

    it("returns role 0 for an unknown address", async function () {
      expect((await c.registry.participant(c.outsider.address)).role).to.equal(ethers.ZeroHash);
    });
  });

  describe("registerPlot / getPlot / plotCount", function () {
    it("registers a plot owned by the sender with ids starting at 1", async function () {
      await expect(c.registry.connect(c.forestOwner).registerPlot(GEO, "Plot A"))
        .to.emit(c.registry, "PlotRegistered")
        .withArgs(1n, c.forestOwner.address, GEO, "Plot A");
      const p = await c.registry.getPlot(1);
      expect([p.owner, p.geoHash, p.label, p.checkDone]).to.deep.equal([c.forestOwner.address, GEO, "Plot A", false]);
      expect(await c.registry.plotCount()).to.equal(1n);
    });

    it("reverts AccessControlUnauthorizedAccount for a non-forest-owner", async function () {
      await unauthorized(
        c.registry.connect(c.harvester).registerPlot(GEO, "X"),
        c.harvester.address,
        FOREST_OWNER,
      );
    });

    it("reverts MissingGeolocation for a zero geoHash", async function () {
      await expect(
        c.registry.connect(c.forestOwner).registerPlot(ethers.ZeroHash, "X"),
      ).to.be.revertedWithCustomError(c.registry, "MissingGeolocation");
    });

    it("reverts UnknownPlot for ids 0 and above plotCount", async function () {
      for (const id of [0, 1]) {
        await expect(c.registry.getPlot(id)).to.be.revertedWithCustomError(c.registry, "UnknownPlot").withArgs(id);
      }
    });
  });

  describe("recordCheck", function () {
    beforeEach(async function () {
      await addPlots(1);
    });

    it("stores the result, time and evidence and overwrites a previous result", async function () {
      await expect(c.registry.connect(c.oracle).recordCheck(1, true, EVIDENCE))
        .to.emit(c.registry, "CheckRecorded")
        .withArgs(1n, true, EVIDENCE);
      let p = await c.registry.getPlot(1);
      expect([p.checkDone, p.checkPassed, p.evidenceHash]).to.deep.equal([true, true, EVIDENCE]);
      expect(p.checkedAt).to.equal(BigInt(await networkHelpers.time.latest()));

      await c.registry.connect(c.oracle).recordCheck(1, false, DOC);
      p = await c.registry.getPlot(1);
      expect([p.checkPassed, p.evidenceHash]).to.deep.equal([false, DOC]);
    });

    it("reverts AccessControlUnauthorizedAccount for a non-oracle", async function () {
      await unauthorized(
        c.registry.connect(c.forestOwner).recordCheck(1, true, EVIDENCE),
        c.forestOwner.address,
        ORACLE,
      );
    });

    it("reverts UnknownPlot", async function () {
      await expect(c.registry.connect(c.oracle).recordCheck(9, true, EVIDENCE))
        .to.be.revertedWithCustomError(c.registry, "UnknownPlot")
        .withArgs(9n);
    });
  });

  describe("recordPermit / getPermit / permitCount", function () {
    beforeEach(async function () {
      await addPlots(2);
    });

    it("records planned volume per plot with nothing used", async function () {
      await expect(record([1, 2], [m3(20), m3(15)]))
        .to.emit(c.registry, "PermitRecorded")
        .withArgs(1n, c.harvester.address, [1n, 2n], [m3(20), m3(15)], c.validUntil);
      const p = await c.registry.getPermit(1);
      expect(p.harvester).to.equal(c.harvester.address);
      expect(p.plotIds).to.deep.equal([1n, 2n]);
      expect(p.plannedVolumes).to.deep.equal([m3(20), m3(15)]);
      expect(p.usedVolumes).to.deep.equal([0n, 0n]);
      expect([p.validUntil, p.docHash]).to.deep.equal([BigInt(c.validUntil), DOC]);
      expect(await c.registry.permitCount()).to.equal(1n);
    });

    it("reverts AccessControlUnauthorizedAccount for a non-oracle", async function () {
      await unauthorized(
        c.registry.connect(c.harvester).recordPermit(c.harvester.address, [1], [1n], c.validUntil, DOC),
        c.harvester.address,
        ORACLE,
      );
    });

    it("reverts NotHarvester for a permit holder without the HARVESTER role", async function () {
      for (const holder of [c.sawmill.address, c.outsider.address]) {
        await expect(c.registry.connect(c.oracle).recordPermit(holder, [1], [1n], c.validUntil, DOC))
          .to.be.revertedWithCustomError(c.registry, "NotHarvester")
          .withArgs(holder);
      }
    });

    it("reverts EmptyPlotList", async function () {
      await expect(record([], [])).to.be.revertedWithCustomError(c.registry, "EmptyPlotList");
    });

    it("reverts LengthMismatch without one planned volume per plot", async function () {
      await expect(record([1, 2], [1n])).to.be.revertedWithCustomError(c.registry, "LengthMismatch");
    });

    it("reverts UnknownPlot", async function () {
      await expect(record([1, 9], [1n, 1n])).to.be.revertedWithCustomError(c.registry, "UnknownPlot").withArgs(9n);
    });

    it("reverts DuplicatePlot", async function () {
      await expect(record([1, 1], [1n, 1n])).to.be.revertedWithCustomError(c.registry, "DuplicatePlot").withArgs(1n);
    });

    it("reverts InvalidVolume for a zero planned volume", async function () {
      await expect(record([1, 2], [1n, 0n])).to.be.revertedWithCustomError(c.registry, "InvalidVolume");
    });

    it("reverts PlotAlreadyPermitted while the latest permit is valid, recording nothing (ADR-0009)", async function () {
      await record([2], [m3(1)]);
      await expect(record([1, 2], [m3(1), m3(1)]))
        .to.be.revertedWithCustomError(c.registry, "PlotAlreadyPermitted")
        .withArgs(2n, 1n);
      expect(await c.registry.permitCount()).to.equal(1n);
      expect(await c.registry.latestPermitOf(1)).to.equal(0n);
    });

    it("allows a new permit once the previous one has expired", async function () {
      await record([1], [m3(1)]);
      await networkHelpers.time.increaseTo(c.validUntil + 1);
      await record([1], [m3(2)], c.validUntil + 30 * DAY);
      expect(await c.registry.latestPermitOf(1)).to.equal(2n);
    });

    it("reverts UnknownPermit for ids 0 and above permitCount", async function () {
      for (const id of [0, 1]) {
        await expect(c.registry.getPermit(id))
          .to.be.revertedWithCustomError(c.registry, "UnknownPermit")
          .withArgs(id);
      }
    });
  });

  describe("permit views", function () {
    beforeEach(async function () {
      await addPlots(3);
      await record([1, 2], [m3(20), m3(15)]);
    });

    it("permitCoversPlot is true only for listed plots", async function () {
      expect(await c.registry.permitCoversPlot(1, 2)).to.equal(true);
      expect(await c.registry.permitCoversPlot(1, 3)).to.equal(false);
      await expect(c.registry.permitCoversPlot(9, 1)).to.be.revertedWithCustomError(c.registry, "UnknownPermit");
    });

    it("latestPermitOf is 0 for a plot without a permit", async function () {
      expect(await c.registry.latestPermitOf(1)).to.equal(1n);
      expect(await c.registry.latestPermitOf(3)).to.equal(0n);
    });

    it("isPermitValid holds up to and including validUntil", async function () {
      await networkHelpers.time.increaseTo(c.validUntil);
      expect(await c.registry.isPermitValid(1)).to.equal(true);
      await networkHelpers.time.increaseTo(c.validUntil + 1);
      expect(await c.registry.isPermitValid(1)).to.equal(false);
    });

    it("isPermitValid is false for an unknown permit", async function () {
      expect(await c.registry.isPermitValid(0)).to.equal(false);
      expect(await c.registry.isPermitValid(9)).to.equal(false);
    });

    it("remainingVolume reverts PlotNotInPermit for an unlisted plot", async function () {
      expect(await c.registry.remainingVolume(1, 2)).to.equal(m3(15));
      await expect(c.registry.remainingVolume(1, 3))
        .to.be.revertedWithCustomError(c.registry, "PlotNotInPermit")
        .withArgs(1n, 3n);
    });
  });

  describe("isPlotCompliant", function () {
    beforeEach(async function () {
      await addPlots(1);
    });

    it("needs both a passed check and a recorded permit", async function () {
      expect(await c.registry.isPlotCompliant(1)).to.equal(false);
      await c.registry.connect(c.oracle).recordCheck(1, true, EVIDENCE);
      expect(await c.registry.isPlotCompliant(1)).to.equal(false);
      await record([1], [m3(1)]);
      expect(await c.registry.isPlotCompliant(1)).to.equal(true);
    });

    it("is false after a failed check", async function () {
      await record([1], [m3(1)]);
      await c.registry.connect(c.oracle).recordCheck(1, false, EVIDENCE);
      expect(await c.registry.isPlotCompliant(1)).to.equal(false);
    });

    it("stays true after the permit expires (ADR-0010)", async function () {
      await c.registry.connect(c.oracle).recordCheck(1, true, EVIDENCE);
      await record([1], [m3(1)]);
      await networkHelpers.time.increaseTo(c.validUntil + 1);
      expect(await c.registry.isPlotCompliant(1)).to.equal(true);
    });

    it("reverts UnknownPlot", async function () {
      await expect(c.registry.isPlotCompliant(9)).to.be.revertedWithCustomError(c.registry, "UnknownPlot");
    });
  });

  describe("setBatchToken", function () {
    it("stores the BatchToken address once, then reverts BatchTokenAlreadySet", async function () {
      await c.registry.setBatchToken(c.batchTokenStub.address);
      expect(await c.registry.batchToken()).to.equal(c.batchTokenStub.address);
      await expect(c.registry.setBatchToken(c.outsider.address)).to.be.revertedWithCustomError(
        c.registry,
        "BatchTokenAlreadySet",
      );
    });

    it("reverts AccessControlUnauthorizedAccount for a non-admin", async function () {
      await unauthorized(
        c.registry.connect(c.oracle).setBatchToken(c.oracle.address),
        c.oracle.address,
        ADMIN,
      );
    });
  });

  describe("consumePermitVolume", function () {
    const consume = (plots: number[], volumes: bigint[], permitId = 1) =>
      c.registry.connect(c.batchTokenStub).consumePermitVolume(permitId, plots, volumes);

    beforeEach(async function () {
      await addPlots(3);
      await record([1, 2], [m3(20), m3(15)]);
      await c.registry.setBatchToken(c.batchTokenStub.address);
    });

    it("uses up volume per plot, down to exactly zero", async function () {
      await consume([2, 1], [m3(15), m3(17)]);
      expect((await c.registry.getPermit(1)).usedVolumes).to.deep.equal([m3(17), m3(15)]);
      expect(await c.registry.remainingVolume(1, 1)).to.equal(m3(3));
      expect(await c.registry.remainingVolume(1, 2)).to.equal(0n);
    });

    it("reverts OnlyBatchToken for any other caller, including the admin", async function () {
      for (const caller of [c.admin, c.harvester]) {
        await expect(c.registry.connect(caller).consumePermitVolume(1, [1], [1n])).to.be.revertedWithCustomError(
          c.registry,
          "OnlyBatchToken",
        );
      }
    });

    it("reverts PermitVolumeExceeded and consumes nothing (all-or-nothing)", async function () {
      await expect(consume([1, 2], [m3(1), m3(15) + 1n]))
        .to.be.revertedWithCustomError(c.registry, "PermitVolumeExceeded")
        .withArgs(1n, 2n, m3(15) + 1n, m3(15));
      expect((await c.registry.getPermit(1)).usedVolumes).to.deep.equal([0n, 0n]);
    });

    it("counts a plot listed twice against the same cap", async function () {
      await expect(consume([1, 1], [m3(11), m3(10)]))
        .to.be.revertedWithCustomError(c.registry, "PermitVolumeExceeded")
        .withArgs(1n, 1n, m3(10), m3(9));
    });

    it("reverts PlotNotInPermit", async function () {
      await expect(consume([3], [1n])).to.be.revertedWithCustomError(c.registry, "PlotNotInPermit").withArgs(1n, 3n);
    });

    it("reverts UnknownPermit", async function () {
      await expect(consume([1], [1n], 9)).to.be.revertedWithCustomError(c.registry, "UnknownPermit").withArgs(9n);
    });

    it("reverts LengthMismatch", async function () {
      await expect(consume([1, 2], [1n])).to.be.revertedWithCustomError(c.registry, "LengthMismatch");
    });
  });

  describe("with the real BatchToken", function () {
    it("mintFromPermit consumes registry volume and cannot exceed it", async function () {
      const token = await ethers.deployContract("BatchToken", [await c.registry.getAddress()]);
      await c.registry.setBatchToken(await token.getAddress());
      await addPlots(1);
      await c.registry.connect(c.oracle).recordCheck(1, true, EVIDENCE);
      await record([1], [m3(20)]);
      await token.connect(c.harvester).mintFromPermit(1, [1], [m3(17)], "spruce logs", DOC);
      expect(await c.registry.remainingVolume(1, 1)).to.equal(m3(3));
      await expect(token.connect(c.harvester).mintFromPermit(1, [1], [m3(4)], "spruce logs", DOC))
        .to.be.revertedWithCustomError(c.registry, "PermitVolumeExceeded")
        .withArgs(1n, 1n, m3(4), m3(3));
      expect(await token.isEudrReady(1)).to.equal(true);
    });
  });
});
