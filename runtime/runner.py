import subprocess as sp
import time, json
from tqdm import tqdm
import re

with open("/algorithm/settings.json") as f:
    settings = json.load(f)

simulator_output = open("/output/simulator_output.log", "w+")
simulator_error = open("/output/simulator_error.log", "w+")

algorithm_output = open("/output/algorithm_output.log", "w+")
algorithm_error = open("/output/algorithm_error.log", "w+")

simulator = sp.Popen([
    "java", "-cp", "/data/simulator.jar",
    "org.matsim.remote_drt.example.RunSimulation",
    "--network-path", "/data/network.xml.zst",
    "--demand-path", "/data/demand.xml",
    "--fleet-path", "/data/fleet.xml",
    "--use-automatic-rejection", "true",
    "--output-path", "/output/simulation",
    "--port", "4000"],
    stdout = simulator_output,
    stderr = simulator_error)

algorithm = sp.Popen([
    "uv", "run", "/algorithm/algorithm.py", "4000"],
    stdout = algorithm_output,
    stderr = algorithm_error)

# progress
hour_regex = re.compile("AT ([0-9]{2}):00:00")

previous_hour = 0
previous_runtime = 0.0

simulation_progress = tqdm(total = 24, desc = "Simulation time", position = 0)
timeout_progress = tqdm(total = settings["timeout"], desc = "Timeout", position = 1)

start_time = time.time()
while simulator.poll() is None and algorithm.poll() is None:
    time.sleep(1.0)

    runtime = time.time() - start_time
    if time.time() - start_time > settings["timeout"]:
        algorithm_error.write("!!! RUNTIME LIMIT REACHED: The algorithm has reached the runtime limit of {} seconds".format(settings["timeout"]))
        
        algorithm.terminate()
        simulator.terminate()

        break

    with open("/output/simulator_output.log") as f:
        for line in f:
            m = hour_regex.search(line)
            if m:
                current_hour = int(m.group(1))

                if current_hour > previous_hour:
                    simulation_progress.update(current_hour - previous_hour)
                    previous_hour = current_hour

    runtime = int(runtime)
    timeout_progress.update(runtime - previous_runtime)
    previous_runtime = runtime

try:
    simulator.wait(30)
    algorithm.wait(30)
except sp.TimeoutExpired:
    pass

simulator_output.close()
simulator_error.close()
algorithm_output.close()
algorithm_error.close()

with open("/output/status.json", "w+") as f:
    json.dump({
        "simulator": simulator.poll(),
        "algorithm": algorithm.poll()
    }, f, indent = 2)
