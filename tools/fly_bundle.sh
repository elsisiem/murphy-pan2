#!/usr/bin/env bash
# Build the Fly.io deploy context in .flyctx (hardlinks). Stored runs reference absolute clip paths, so the image mirrors /home/hatem/pan2hack.
# Usage: tools/fly_bundle.sh && cd .flyctx && flyctl deploy --remote-only
set -e
cd "$(dirname "$0")/.."
CTX=.flyctx; R=$CTX/home/hatem/pan2hack; M=$R/murphy
rm -rf $CTX; mkdir -p $M/runs $M/scenes $M/story $M/dataset $R/engine $R/tests
cp Dockerfile fly.toml $CTX/
printf '**/__pycache__\n**/*.pyc\n' > $CTX/.dockerignore
for d in agents gateway server share cli web tools; do cp -al $d $M/; done
cp -rl scenes/img scenes/hero scenes/*.json $M/scenes/
mkdir -p $M/engine && cp -l engine/pan.py $M/engine/
cp -rl story/deck $M/story/
cp -l dataset/*.md dataset/*.py dataset/*.jsonl $M/dataset/ 2>/dev/null || true; [ -z "$MINIMAL" ] && cp -rl dataset/images $M/dataset/ || true
cp -rl runs/_*.json $M/runs/
RUNSET="runs/bench-*"; [ -n "$MINIMAL" ] && RUNSET="runs/bench-142531-0ef0"   # MINIMAL=1: only the stage/hero runs (slow uplink)
for r in $RUNSET runs/hero-construction-v2 runs/live-141814-816b runs/live-150312-afd0 runs/hero-142513-27b1; do
  [ -d "$r" ] && cp -rl "$r" $M/runs/
done
[ -f FLY_URL ] && cp FLY_URL $M/PUBLIC_URL
cp -l ../engine/pan.py $R/engine/; [ -z "$MINIMAL" ] && cp -rl ../engine/cache $R/engine/ 2>/dev/null || true
cp -rl ../tests/photos $R/tests/
du -sh $CTX
