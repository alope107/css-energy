#!/bin/bash
# run2.sh — phase 2: kft, static-k variants (R=32), and R=256 slopes; results/p2-*.txt
cd "$(dirname "$0")"; export NODE_PATH=/workspaces/css-energy/css-physics/node_modules; mkdir -p results
for N in ${NS:-8 32 128 512 2048}; do
  P=""; for m in none none kft kf kf.s grid grid.s fn2 fn2.s fn3 fn3.s tree8 tree4 flat flat.s anchor.s cq.s; do P="$P pages/$m-$N-32.html"; done
  taskset -c 6,7 node bench.js -r 5 --json $P > results/p2-$N-32.txt 2>&1
done
for N in 128 2048; do
  P=""; for m in none none fn2 fn3 tree8 grid kft flat; do P="$P pages/$m-$N-256.html"; done
  taskset -c 6,7 node bench.js -r 5 --json $P > results/p2-$N-256.txt 2>&1
done
