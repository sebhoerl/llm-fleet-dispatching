#/bin/bash
set -e

# go to runtime
cd runtime

# clean up
rm -rf data
mkdir data
cd data

# clone and checkout
git clone https://github.com/sebhoerl/matsim-remote-drt.git

cd matsim-remote-drt
git checkout d49f731

# build simulator
mvn clean package -Pstandalone

# generate demand
cd examples
uv run demand/generate.py \
  --attractors-path demand/attractors.gpkg \
  --output-path ../scenario/demand.xml \
  --requests 2000
cd ..

# generate fleet
java -cp target/remote-drt-*-SNAPSHOT.jar \
    org.matsim.remote_drt.example.RunGenerateFleet \
    --network-path scenario/paris.xml.zst \
    --output-path scenario/fleet.xml \
    --fleet-size 25 --seats 4

# prepare data
cp target/remote-drt-*-SNAPSHOT.jar ../simulator.jar
cp scenario/paris.xml.zst ../network.xml.zst
cp scenario/demand.xml ../demand.xml
cp scenario/fleet.xml ../fleet.xml
cp examples/uv.lock ../uv.lock
cp examples/pyproject.toml ../pyproject.toml
cp docs/schema.md ../schema.md

mkdir ../examples
cp examples/*.py ../examples

rm -rf matsim-remote-drt.git

# build container
cd ..
cd .. # back to /runtime

docker build -t dispatching-container \
  --build-arg RUN_USER=$(id -u) --build-arg RUN_GROUP=$(id -g) .
