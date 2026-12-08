# 0008. One ERC-721 token per batch, volume stored as an attribute

- Status: Accepted
- Date: 2026-12-08

## Context
Each batch must be unique, carry its own origin plots and parents, and be split/merged with volume
conservation.

## Decision
Each batch is one ERC-721 token whose struct holds species, volume (litres), parents, origin plots,
status and document hash. Splits/merges retire the input tokens and mint new ones
(`transform`). Standard ERC-721 transfers are disabled; custody moves only via `offer`/`accept`.

## Alternatives considered
- **ERC-1155 / fungible volume units** — would let volume flow freely but loses the per-batch
  identity and parent links that make tracing possible.
- **Plain struct registry without a token standard** — works, but the token framing ("token follows
  the wood") is central to the project story and lets standard explorers/wallets show holdings.

## Consequences
History is a DAG of tokens, which the trace view walks. Merging many inputs makes origin-plot
lists grow; acceptable at prototype scale (gas measured in the results).
