#!/bin/sh
# Apple Silicon, Xcode command line tools, rustup and uv.
set -eu
cd "$(dirname "$0")"
rev=23c71da5e946dfe5b6e7db82c2907993cdd2837d
if [ ! -d vendor/rua ]; then
  git init -q vendor/rua
  git -C vendor/rua fetch --depth=1 https://github.com/Hebbian-Robotics/rua "$rev"
  git -C vendor/rua checkout -q --detach FETCH_HEAD
fi
[ "$(git -C vendor/rua rev-parse HEAD)" = "$rev" ] || { echo "Expected RUA $rev"; exit 1; }
uv sync --extra mujoco --python 3.14 --locked
cd vendor/rua
if ! command -v protoc >/dev/null; then
  uv pip install --target .protoc protoc-wheel-0==30.2
  export PATH="$PWD/.protoc/protoc/data/bin:$PATH"
fi
export CC=clang CXX=clang++ CARGO_PROFILE_DEV_DEBUG=0
uv run --locked rua-dev setup
PYTHONPATH=examples/mujoco_sim .venv/bin/python -c 'import so101_model as s; print(s.prepare_so101_mujoco_model(s.So101MujocoModelPin.load()))'
cargo build --locked -p hebbian-rua-server -p livekit-cameras
