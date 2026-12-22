#!/bin/bash
# runall.sh R [rounds] — bench.js for every N at R readers; results/bench-N-R.txt
cd "$(dirname "$0")"; R=$1; RO=${2:-5}; mkdir -p results
export NODE_PATH=/workspaces/css-energy/css-physics/node_modules
for N in ${NS:-8 32 128 512 2048}; do
  P=""; for m in none none direct flat nest2 fn2 fn3 cq cqn anchor anchorf grid kf kfu; do P="$P pages/$m-$N-$R.html"; done
  taskset -c 6,7 node bench.js -r $RO --json $P > results/bench-$N-$R.txt 2>&1
done
