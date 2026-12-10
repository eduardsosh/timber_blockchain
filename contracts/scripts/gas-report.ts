// Gas per business step for the example scenario (metric M3). `npm run gas-report`
// Uses the real TimberRegistry; the MockTimberRegistry fallback (registry steps skipped) is only
// for a checkout without it.
import hre, { network } from "hardhat";
import type { Contract, ContractTransactionResponse, Signer } from "ethers";

const { ethers } = await network.getOrCreate();
const role = (name: string) => ethers.id(name);
const DOC = ethers.id("document");
const m3 = (x: number) => BigInt(x * 1000);

const [admin, oracle, forestOwner, harvester, haulier, sawmill, exporter] = await ethers.getSigners();
const useRealRegistry = await hre.artifacts.artifactExists("TimberRegistry");

type Row = { step: string; gas: bigint[] };
const rows = new Map<string, Row>();

async function measure(step: string, tx: Promise<ContractTransactionResponse>) {
  const receipt = await (await tx).wait();
  if (!receipt) throw new Error(`no receipt for ${step}`);
  const row = rows.get(step) ?? { step, gas: [] };
  row.gas.push(receipt.gasUsed);
  rows.set(step, row);
  return receipt;
}

// --- setup (not measured) ---
const participants: [string, string, string][] = [
  [oracle.address, "ORACLE", "State Forest Service (mock)"],
  [forestOwner.address, "FOREST_OWNER", "Forest owner Jānis Bērziņš"],
  [harvester.address, "HARVESTER", "MežaCirte SIA"],
  [haulier.address, "HAULIER", "KokVedējs SIA"],
  [sawmill.address, "SAWMILL", "Zāģētava Vidzeme SIA"],
  [exporter.address, "EXPORTER", "Baltic Timber Export SIA"],
];
const validUntil = (await ethers.provider.getBlock("latest"))!.timestamp + 365 * 24 * 3600;

let plots: bigint[];
const registry = (await ethers.deployContract(
  useRealRegistry ? "TimberRegistry" : "MockTimberRegistry",
)) as unknown as Contract;
const as = (s: Signer) => registry.connect(s) as Contract;
const token = await ethers.deployContract("BatchToken", [await registry.getAddress()]);
await (await registry.setBatchToken(await token.getAddress())).wait();

if (useRealRegistry) {
  for (const [addr, r, name] of participants) {
    await measure("registerParticipant (admin, one-off)", registry.registerParticipant(addr, role(r), name));
  }
  plots = [];
  for (const label of ["Plot A", "Plot B", "Plot C", "Plot D"]) {
    await measure(
      "registerPlot (forest owner)",
      as(forestOwner).registerPlot(ethers.sha256(ethers.toUtf8Bytes(label)), label),
    );
    plots.push(BigInt(plots.length + 1));
  }
  for (const p of plots) {
    await measure("recordCheck (satellite oracle)", as(oracle).recordCheck(p, true, DOC));
  }
  await measure(
    "recordPermit, 2 plots (SFS oracle)",
    as(oracle).recordPermit(harvester.address, [plots[0], plots[1]], [m3(20), m3(15)], validUntil, DOC),
  );
  await measure(
    "recordPermit, 2 plots (SFS oracle)",
    as(oracle).recordPermit(harvester.address, [plots[2], plots[3]], [m3(18), m3(16)], validUntil, DOC),
  );
} else {
  for (const [addr, r, name] of participants) await (await registry.setParticipant(addr, role(r), name)).wait();
  plots = [1n, 2n, 3n, 4n];
  for (const p of plots) await (await registry.setPlotCompliant(p, true)).wait();
  await (await registry.addPermit(harvester.address, [1n, 2n], [m3(20), m3(15)], validUntil)).wait();
  await (await registry.addPermit(harvester.address, [3n, 4n], [m3(18), m3(16)], validUntil)).wait();
}

// --- batch steps (measured) ---
const [A, B, C, D] = plots;
const t = (s: typeof harvester) => token.connect(s);
await measure("mintFromPermit, 2 plots (harvester)", t(harvester).mintFromPermit(1, [A, B], [m3(17), m3(13)], "spruce logs", DOC));
await measure("mintFromPermit, 2 plots (harvester)", t(harvester).mintFromPermit(2, [C, D], [m3(16), m3(14)], "pine logs", DOC));

async function handOver(id: number, from: typeof harvester, to: typeof harvester) {
  await measure("offer (sender)", t(from).offer(id, to.address));
  await measure("accept (receiver)", t(to).accept(id));
}
for (const id of [1, 2]) {
  await handOver(id, harvester, haulier);
  await handOver(id, haulier, sawmill);
}
await measure(
  "transform 2→1: saw L-17 + L-22 into S-45 (sawmill)",
  t(sawmill).transform([1, 2], [{ species: "sawn boards", volume: m3(33) }], DOC),
);
await measure(
  "transform 1→2: split S-45 into E-1 + E-2 (sawmill)",
  t(sawmill).transform(
    [3],
    [
      { species: "sawn boards", volume: m3(20) },
      { species: "sawn boards", volume: m3(13) },
    ],
    DOC,
  ),
);
for (const id of [4, 5]) await handOver(id, sawmill, exporter);
for (const id of [4, 5]) {
  if (!(await token.isEudrReady(id))) throw new Error(`batch ${id} should be EUDR-ready`);
}

// --- report ---
const fmt = (n: bigint) => n.toLocaleString("en-US");
const lines = [
  `Gas per business step, example scenario A–D → E-1/E-2 ` +
    `(${useRealRegistry ? "TimberRegistry" : "MockTimberRegistry — registry steps not measured"}; ` +
    `solc 0.8.28, optimizer 200 runs, viaIR)`,
  "",
  "| Business step | Tx | Gas per tx (avg) | Gas total |",
  "|---|---:|---:|---:|",
];
let txTotal = 0;
let gasTotal = 0n;
for (const { step, gas } of rows.values()) {
  const sum = gas.reduce((a, b) => a + b, 0n);
  txTotal += gas.length;
  gasTotal += sum;
  lines.push(`| ${step} | ${gas.length} | ${fmt(sum / BigInt(gas.length))} | ${fmt(sum)} |`);
}
lines.push(`| **Whole scenario** | **${txTotal}** | | **${fmt(gasTotal)}** |`);
console.log(lines.join("\n"));
