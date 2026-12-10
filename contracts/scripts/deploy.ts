import { mkdir, writeFile } from "node:fs/promises";
import hre, { network } from "hardhat";

const { ethers } = await network.getOrCreate();

const PARTICIPANTS: [role: string, name: string][] = [
  ["ORACLE", "State Forest Service (mock)"],
  ["FOREST_OWNER", "Forest owner Jānis Bērziņš"],
  ["HARVESTER", "MežaCirte SIA"],
  ["HAULIER", "KokVedējs SIA"],
  ["SAWMILL", "Zāģētava Vidzeme SIA"],
  ["EXPORTER", "Baltic Timber Export SIA"],
  ["AUDITOR", "EUDR auditor"],
];

const signers = await ethers.getSigners();

const registry = await ethers.deployContract("TimberRegistry");
await registry.waitForDeployment();
const token = await ethers.deployContract("BatchToken", [await registry.getAddress()]);
await token.waitForDeployment();
await (await registry.setBatchToken(await token.getAddress())).wait();

for (const [i, [role, name]] of PARTICIPANTS.entries()) {
  await (await registry.registerParticipant(signers[i + 1].address, ethers.id(role), name)).wait();
}

const describeContract = async (name: string, address: string) => ({
  address,
  abi: (await hre.artifacts.readArtifact(name)).abi,
});

const deployment = {
  chainId: Number((await ethers.provider.getNetwork()).chainId),
  contracts: {
    TimberRegistry: await describeContract("TimberRegistry", await registry.getAddress()),
    BatchToken: await describeContract("BatchToken", await token.getAddress()),
  },
};

const directory = new URL("../deployments/", import.meta.url);
await mkdir(directory, { recursive: true });
await writeFile(new URL("localhost.json", directory), JSON.stringify(deployment, null, 2) + "\n", "utf8");

console.log(`TimberRegistry ${deployment.contracts.TimberRegistry.address}`);
console.log(`BatchToken     ${deployment.contracts.BatchToken.address}`);
