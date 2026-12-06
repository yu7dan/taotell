#!/bin/bash
# Start a local subtensor chain for G1 development evidence.
#
# This is a re-runnable mirror of the upstream scripts/localnet.sh start path:
# build the raw chainspec from the `local` chain and run the three authorities
# (one/two/three) with RPC on 127.0.0.1:9944. It is NOT a public testnet: the
# evidence written with it is labelled "local chain".
#
# Prereqs (see docs/evidence/g1.md for the exact commands used):
#   - node binary: <repo>/target/fast-runtime/release/node-subtensor
#     built with: cargo build --release -p node-subtensor \
#                 --features "pow-faucet metadata-hash fast-runtime"
#   - env: SUBTENSOR_SRC (default /tmp/subtensor), LOCALNET_DATA (default /tmp/g1-localnet)
#
# Usage:
#   scripts/g1/localnet.sh start     # build spec, start 3 nodes, wait for RPC
#   scripts/g1/localnet.sh stop      # stop the recorded PIDs
#   scripts/g1/localnet.sh status    # show PIDs and storage paths
set -uo pipefail

SUBTENSOR_SRC="${SUBTENSOR_SRC:-/tmp/subtensor}"
NODE_BINARY="${NODE_BINARY:-$SUBTENSOR_SRC/target/fast-runtime/release/node-subtensor}"
LOCALNET_DATA="${LOCALNET_DATA:-/tmp/g1-localnet}"
SPEC="$LOCALNET_DATA/spec/local.json"
PID_FILE="$LOCALNET_DATA/pids"
RC_PORT="${RC_PORT:-9944}"

fail() { echo "error: $*" >&2; exit 1; }

[ -x "$NODE_BINARY" ] || fail "node binary not found: $NODE_BINARY (build it first, see header)"

stop_nodes() {
  [ -f "$PID_FILE" ] || { echo "no pid file $PID_FILE"; return 0; }
  while read -r pid; do
    kill -TERM "$pid" 2>/dev/null || true
  done <"$PID_FILE"
  for _ in $(seq 1 30); do
    alive=0
    while read -r pid; do
      kill -0 "$pid" 2>/dev/null && alive=1
    done <"$PID_FILE"
    [ "$alive" -eq 0 ] && break
    sleep 1
  done
  while read -r pid; do
    kill -KILL "$pid" 2>/dev/null || true
  done <"$PID_FILE"
  rm -f "$PID_FILE"
  echo "stopped localnet"
}

start_nodes() {
  mkdir -p "$LOCALNET_DATA/spec" "$LOCALNET_DATA/logs"
  echo "building raw chainspec from chain 'local'"
  "$NODE_BINARY" build-spec --disable-default-bootnode --raw --chain local >"$SPEC" || fail "build-spec failed"
  for node in one two three; do
    rm -rf "$LOCALNET_DATA/$node"
    "$NODE_BINARY" key generate-node-key --chain="$SPEC" --base-path "$LOCALNET_DATA/$node" >/dev/null 2>&1 || true
  done
  "$NODE_BINARY" key insert --base-path "$LOCALNET_DATA/three" --chain="$SPEC" \
    --scheme Sr25519 --suri "//Three" --key-type aura >/dev/null 2>&1
  "$NODE_BINARY" key insert --base-path "$LOCALNET_DATA/three" --chain="$SPEC" \
    --scheme Ed25519 --suri "//Three" --key-type gran >/dev/null 2>&1

  "$NODE_BINARY" --base-path "$LOCALNET_DATA/one" --chain="$SPEC" --one \
    --port 30334 --rpc-port "$RC_PORT" --validator --rpc-cors=all \
    --allow-private-ipv4 --discover-local --unsafe-force-node-key-generation \
    >"$LOCALNET_DATA/logs/one.log" 2>&1 &
  echo $! >"$PID_FILE"
  "$NODE_BINARY" --base-path "$LOCALNET_DATA/two" --chain="$SPEC" --two \
    --port 30335 --rpc-port 9945 --validator --rpc-cors=all \
    --allow-private-ipv4 --discover-local --unsafe-force-node-key-generation \
    >"$LOCALNET_DATA/logs/two.log" 2>&1 &
  echo $! >>"$PID_FILE"
  "$NODE_BINARY" --base-path "$LOCALNET_DATA/three" --chain="$SPEC" --name Three \
    --port 30336 --rpc-port 9946 --validator --rpc-cors=all \
    --allow-private-ipv4 --discover-local --unsafe-force-node-key-generation \
    >"$LOCALNET_DATA/logs/three.log" 2>&1 &
  echo $! >>"$PID_FILE"

  echo "waiting for RPC on 127.0.0.1:$RC_PORT"
  for _ in $(seq 1 120); do
    if curl -s -m 1 -o /dev/null -X POST -H 'Content-Type: application/json' \
      --data '{"jsonrpc":"2.0","id":1,"method":"system_health","params":[]}' \
      "http://127.0.0.1:$RC_PORT"; then
      echo "localnet up: ws://127.0.0.1:$RC_PORT (logs: $LOCALNET_DATA/logs)"
      return 0
    fi
    sleep 1
  done
  tail -20 "$LOCALNET_DATA/logs/one.log" >&2
  fail "localnet did not answer on port $RC_PORT"
}

case "${1:-start}" in
  start) start_nodes ;;
  stop) stop_nodes ;;
  status)
    [ -f "$PID_FILE" ] && cat "$PID_FILE" || echo "not running"
    echo "data: $LOCALNET_DATA"
    echo "binary: $NODE_BINARY"
    ;;
  *) fail "usage: $0 {start|stop|status}" ;;
esac
