#!/bin/sh
set -eu
cd "$(dirname "$0")"
network=${COURSE_DOCKER_NETWORK:-bridge}
docker run --rm --network "$network" -e SILICONFLOW_API_KEY -e COURSE_JDBC_URL \
  -v "$PWD:/demo" -w /demo maven:3.9.6-eclipse-temurin-17 \
  sh -c 'mvn -q package dependency:build-classpath -Dmdep.outputFile=classpath.txt && java -cp "target/classes:$(cat classpath.txt)" "$@"' sh "$@"
