"""TaoTell oracle: the chain-native forecasting mechanism.

Everything a validator needs is on chain: questions are derived from chain
state, forecasts are drand-timelocked commitments in chain state at the
round's close block, and outcomes are read from a pinned block. A validator is
therefore a pure function of chain state, and two independent validators
compute byte-identical weight vectors without talking to each other.

Modules
-------
contribution  integer scoring: significance gate, contribution fit, weights
sheet         forecast sheet wire format (the bytes a miner seals on chain)
"""
