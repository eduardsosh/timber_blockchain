"""Demo companies and their custodial keys (ADR-0004).

These are Hardhat's default dev accounts (mnemonic "test test ... junk"). The keys are public
knowledge: never use them on any real network.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ledger.base import Role


@dataclass(frozen=True)
class DemoAccount:
    key: str  # used as `actor` in LedgerService calls
    index: int  # Hardhat account index
    address: str
    private_key: str
    role: Role | None  # None = admin (DEFAULT_ADMIN_ROLE) or unregistered spare
    name: str
    can_log_in: bool = True


ACCOUNTS: list[DemoAccount] = [
    DemoAccount(
        "admin",
        0,
        "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266",
        "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80",
        None,
        "Consortium admin",
        can_log_in=False,
    ),
    DemoAccount(
        "oracle",
        1,
        "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
        "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
        Role.ORACLE,
        "State Forest Service (mock)",
        can_log_in=False,
    ),
    DemoAccount(
        "forest_owner",
        2,
        "0x3C44CdDdB6a900fa2b585dd299e03d12FA4293BC",
        "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
        Role.FOREST_OWNER,
        "Forest owner Jānis Bērziņš",
    ),
    DemoAccount(
        "harvester",
        3,
        "0x90F79bf6EB2c4f870365E785982E1f101E93b906",
        "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
        Role.HARVESTER,
        "MežaCirte SIA",
    ),
    DemoAccount(
        "haulier",
        4,
        "0x15d34AAf54267DB7D7c367839AAf71A00a2C6A65",
        "0x47e179ec197488593b187f80a00eb0da91f1b9d0b13f8733639f19c30a34926a",
        Role.HAULIER,
        "KokVedējs SIA",
    ),
    DemoAccount(
        "sawmill",
        5,
        "0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc",
        "0x8b3a350cf5c34c9194ca85829a2df0ec3153be0318b5e2d3348e872092edffba",
        Role.SAWMILL,
        "Zāģētava Vidzeme SIA",
    ),
    DemoAccount(
        "exporter",
        6,
        "0x976EA74026E726554dB657fA54763abd0C3a0aa9",
        "0x92db14e403b83dfe3df233f83dfa3a0d7096f21ca9b0d6d6b8d88b2b4ec1564e",
        Role.EXPORTER,
        "Baltic Timber Export SIA",
    ),
    DemoAccount(
        "auditor",
        7,
        "0x14dC79964da2C08b23698B3D3cc7Ca32193d9955",
        "0x4bbbf85ce3377467afe5d46f804f221813b2bb87f24d81f60f1fcdbf7cbf4356",
        Role.AUDITOR,
        "EUDR auditor",
    ),
    # Spare accounts: NOT registered at deploy. Tests use them (e.g. a second harvester).
    DemoAccount(
        "spare1",
        8,
        "0x23618e81E3f5cdF7f54C3d65f7FBc0aBf5B21E8f",
        "0xdbda1821b80551c9d65939329250298aa3472ba22feea921c0cf5d620ea67b97",
        None,
        "Spare account 1",
        can_log_in=False,
    ),
    DemoAccount(
        "spare2",
        9,
        "0xa0Ee7A142d267C1f36714E4a8F75612F20a79720",
        "0x2a871d0798f97d79848a013d4936a73bf4cc922c825d33c1cf7073dff6d409c6",
        None,
        "Spare account 2",
        can_log_in=False,
    ),
]

BY_KEY: dict[str, DemoAccount] = {a.key: a for a in ACCOUNTS}
BY_ADDRESS: dict[str, DemoAccount] = {a.address.lower(): a for a in ACCOUNTS}


def account(key: str) -> DemoAccount:
    try:
        return BY_KEY[key]
    except KeyError:
        raise KeyError(f"unknown demo account {key!r}") from None


def address_of(key: str) -> str:
    return account(key).address


def name_of(address: str) -> str:
    """Display name for an address (falls back to the shortened address)."""
    acc = BY_ADDRESS.get(address.lower())
    return acc.name if acc else f"{address[:6]}…{address[-4:]}"


def registered_at_deploy() -> list[DemoAccount]:
    """Accounts the deploy script registers as participants (everything with a business role)."""
    return [a for a in ACCOUNTS if a.role is not None]
