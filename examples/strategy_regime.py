"""Example miner strategy: trend plus two regime features.

Pass a strategy file to the backtest (offline, on recorded mainnet history) or
to the miner (live, sealing one sheet per round):

    taotell oracle backtest --strategies plugin:examples/strategy_regime.py
    taotell oracle miner --data live --mode plugin:examples/strategy_regime.py \
        --bundle-url https://taotell-site.vercel.app/data/live/bundle.tar.gz \
        --wallet-name <wallet> --hotkey <hotkey>

The reference ``trend`` model's features plus two non-linear terms: the product
of the 1-round and 4-round moves (does a short move continue or reverse a
longer one) and the gap weighted by its own size. On the recorded 27-day
history it lifts own skill over the reference from +6.5% to +8.6% and the
fitted oracle's removed error from 8.1% to 8.8%. A file with a module-level
``forecast(questions, history, period)`` function works too — see
``taotell/oracle/sdk.py`` for the full contract.
"""

from taotell.oracle.sdk import Strategy, features_all

NAME = "regime"


def features(question, sections, lag):
    recent, four_round, volatility, gap, reserve, spot = features_all(question, sections, lag)
    return [recent, four_round, volatility, gap, reserve, spot, recent * four_round * 4.0, abs(gap) * gap]


def strategy() -> Strategy:
    return Strategy(NAME, None, features)
