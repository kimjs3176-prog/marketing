#!/bin/bash
# site/ 에 글꼴과 three.js 를 채워 넣는다 (저장소에는 넣지 않음)
set -e
cd "$(dirname "$0")/.."
npm install --no-audit --no-fund
mkdir -p site/fonts site/jsm
cp ../../docmaster/assets/fonts/Pretendard-*.otf site/fonts/
cp node_modules/three/build/three.module.min.js site/
cp -r node_modules/three/examples/jsm/{postprocessing,shaders,geometries,environments} site/jsm/
