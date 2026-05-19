import os, shutil
from pathlib import Path
import subprocess as sp

import pickle, json, time
import jinja2, glob
import logging
import pandas as pd
import requests
import numpy as np

BUSINESS_MODEL = dict(
    fleet_size = 25,

    cost_per_vehicle = 30,
    cost_per_ride = 0.35,
    cost_per_km = 0.1,

    fare_per_km = 0.3,
    fare_per_ride = 0.5,

    reimbursement_per_min = 0.5
)

class Designer:
    def __init__(self, working_directory: Path, data_path: Path, image: str, endpoint: str, model: str, replay: int, algorithm_timeout: int, llm_timeout: int, log_limit: int, mock_algorithm: str = None, maximum_versions: int = 0):
        self.working_directory = working_directory
        
        self.data_path = data_path
        self.image = image
        self.endpoint = endpoint
        self.model = model
        self.mock_algorithm = mock_algorithm
        self.algorithm_timeout = algorithm_timeout
        self.llm_timeout = llm_timeout
        self.log_limit = log_limit
        self.maximum_versions = maximum_versions

        self.history_path = self.working_directory / "history"

        if not os.path.exists(self.history_path):
            os.makedirs(self.history_path)

        self.versions = len(glob.glob(str(self.history_path / "*")))

        # remove the latest version as it may be incomplete
        if self.versions > 0:
            shutil.rmtree(self._version_path(self.versions - 1))
            self.versions -= 1

        self.replay_length = replay

        self.logger = logging.Logger(Designer)

    def execute(self, code, version: int, request_time: float):
        # prepare algorithm file
        if os.path.exists(self.working_directory / "algorithm"):
            shutil.rmtree(self.working_directory / "algorithm")
        
        os.makedirs(self.working_directory / "algorithm")

        with open(self.working_directory / "algorithm" / "algorithm.py", "w+") as f:
            f.write(code)

        with open(self.working_directory / "algorithm" / "settings.json", "w+") as f:
            json.dump({ "timeout": self.algorithm_timeout }, f)

        # prepare output directory
        if os.path.exists(self.working_directory / "output"):
            shutil.rmtree(self.working_directory / "output")

        os.makedirs(self.working_directory / "output")

        # check data path
        assert os.path.exists(self.data_path / "demand.xml")
        assert os.path.exists(self.data_path / "fleet.xml")
        assert os.path.exists(self.data_path / "network.xml.zst")
        assert os.path.exists(self.data_path / "simulator.jar")

        start_time = time.time()

        sp.check_call(["docker", "run", "--rm",
            "-v", "{}:/data".format(self.data_path.resolve()),
            "-v", "{}:/algorithm".format((self.working_directory / "algorithm").resolve()),
            "-v", "{}:/output:rw".format((self.working_directory / "output").resolve()),
            self.image])
        
        end_time = time.time()

        self._copy(version, self.working_directory / "output" / "simulator_output.log")
        self._copy(version, self.working_directory / "output" / "simulator_error.log")
        self._copy(version, self.working_directory / "output" / "algorithm_output.log")
        self._copy(version, self.working_directory / "output" / "algorithm_error.log")

        with open(self.working_directory / "output" / "status.json") as f:
            status = json.load(f)

        objective = self.calculate_objective(self.working_directory / "output" / "simulation")

        evaluation = {
            "status": status,
            "objective": objective,
            "runtime": np.round(end_time - start_time),
            "request_time": request_time
        }
        
        with open(self._version_path(version) / "evaluation.json", "w+") as f:
            json.dump(evaluation, f)
        
        return evaluation
    
    def calculate_objective(self, simulation_path: Path):
        #stats_path = simulation_path / "drt_customer_stats_drt.csv"

        #if stats_path.exists():
        #    df = pd.read_csv(stats_path, sep = ";")
        #    return int(df["rides"].values[0])

        objective = { "valid": False, "objective": 0 }
        
        service_path = simulation_path / "ITERS/it.0/0.drt_legs_drt.csv"
        rejection_path = simulation_path / "ITERS/it.0/0.drt_rejections_drt.csv"
        distances_path = simulation_path / "drt_vehicle_stats_drt.csv"

        if service_path.exists():
            df = pd.read_csv(service_path, sep = ";")

            delay_min = np.maximum(0.0, df["arrivalTime"] - df["latestArrivalTime"]) / 60.0
            delay_min = delay_min.sum()

            objective["served_on_time"] = int((df["arrivalTime"] <= df["latestArrivalTime"]).sum())
            # objective["objective"] = objective["served_on_time"]

            objective["served"] = len(df)
            objective["served_late"] = objective["served"] - objective["served_on_time"]

            df = pd.read_csv(rejection_path, sep = ";")
            objective["rejected"] = len(df)
            objective["rejected_auto"] = int(df["cause"].eq("auto-reject").sum())
            objective["rejected_external"] = int(df["cause"].eq("external").sum())

            df = pd.read_csv(distances_path, sep = ";")

            case = BUSINESS_MODEL.copy()
            
            case["fleet_distance_km"] = int(np.round(df["totalDistance"].values[0] * 1e-3))
            case["passenger_distance_km"] = int(np.round(df["totalPassengerDistanceTraveled"].values[0] * 1e-3))
            case["fleet_size"] = int(df["vehicles"].values[0])

            case["rides"] = objective["served"]
            case["reimbursed_min"] = int(np.round(delay_min))

            costs = case["cost_per_vehicle"] * case["fleet_size"]
            costs += case["cost_per_ride"] * case["rides"]
            costs += case["cost_per_km"] * case["fleet_distance_km"]
            costs += case["reimbursement_per_min"] * case["reimbursed_min"]
            case["costs"] = int(costs)

            revenue = case["fare_per_ride"] * case["rides"]
            revenue += case["fare_per_km"] * case["passenger_distance_km"]
            case["revenue"] = int(revenue)

            case["profit"] = int(case["revenue"] - case["costs"])

            objective["business"] = case
            objective["objective"] = case["profit"]

            objective["valid"] = True
            
        return objective

    def _prepare_prompt(self, version: int):
        data = {
            "version": version,
            "simulator": { "output": "", "error": "" },
            "algorithm": { "output": "", "error": "", "code": "" },
            "error_repeat": 0
        }

        with open(self._version_path(version) / "evaluation.json") as f:
            data.update(json.load(f))

        with open(self._version_path(version) / "simulator_output.log") as f:
            data["simulator"]["output"] = self._limit_lines(f.read())

        with open(self._version_path(version) / "simulator_error.log") as f:
            data["simulator"]["error"] = self._limit_lines(f.read())

        with open(self._version_path(version) / "algorithm_output.log") as f:
            data["algorithm"]["output"] = self._limit_lines(f.read())

        with open(self._version_path(version) / "algorithm_error.log") as f:
            data["algorithm"]["error"] = self._limit_lines(f.read())
            current_error = data["algorithm"]["error"]

        with open(self._version_path(version) / "algorithm.py") as f:
            data["algorithm"]["code"] = f.read()

        for previous_version in range(version)[::-1]:
            with open(self._version_path(previous_version) / "algorithm_error.log") as f:
                previous_error = self._limit_lines(f.read())

            if previous_error == current_error:
                data["error_repeat"] += 1
            else:
                break
        
        return data
    
    def _limit_lines(self, text: str):
        return "\n".join(text.split("\n")[-self.log_limit:])
    
    def _get_summary(self, version: int):
        with open(self._version_path(version) / "evaluation.json") as f:
            evaluation = json.load(f)

            valid = evaluation["status"]["algorithm"] == 0 
            valid &= evaluation["status"]["simulator"] == 0
            valid &= evaluation["objective"]["valid"]

            return dict(valid = valid, objective = evaluation["objective"]["objective"])
    
    def build_prompt(self, version: int):
        data = dict()

        # prepare most recent version
        if version > 0:
            data["current"] = self._prepare_prompt(version - 1)
        else:
            data["current"] = None

        # prepare history replay
        data["history"] = []

        k = version - 2
        while k >= 0 and len(data["history"]) < self.replay_length:
            if self._get_summary(k)["valid"]:
                data["history"].insert(0, self._prepare_prompt(k))

            k -= 1

        # prepare best
        best_objective = 0
        best_version = None

        for k in range(version):
            valid = self._get_summary(k)
            
            if valid["valid"]:
                if valid["objective"] > best_objective:
                    best_objective = valid["objective"]
                    best_version = k

        if best_version is not None:
            data["best"] = self._prepare_prompt(best_version)

        # prepare examples
        data["examples"] = []

        for example_path in sorted(glob.glob(str(self.data_path / "examples" / "*.py"))):
            if "euclidean" in str(example_path) or "insertion" in str(example_path):
                with open(example_path) as f:
                    data["examples"].append({
                        "name": Path(example_path).name,
                        "code": f.read()
                    })
        
        # prepare schema
        with open(self.data_path / "schema.md") as f:
            data["schema"] = f.read()

        # context
        data["timeout"] = self.algorithm_timeout
        data["log_limit"] = self.log_limit
        data["business_model"] = BUSINESS_MODEL

        # process template
        env = jinja2.Environment(loader = jinja2.FileSystemLoader("."))
        
        template = env.get_template("templates/prompt.md.jinja")
        prompt = template.render(data)

        template = env.get_template("templates/system.md.jinja")
        system_prompt = template.render(data)

        with open(self._version_path(version) / "system_prompt.md", "w+") as f:
            f.write(system_prompt)

        with open(self._version_path(version) / "prompt.md", "w+") as f:
            f.write(prompt)

        return system_prompt, prompt
    
    def request_version(self, system_prompt: str, prompt: str, version: int):
        response = None
        request_time = 0.0

        if self.mock_algorithm is None:
            while response is None or not response.ok:
                try:
                    start_time = time.time()

                    response = requests.post(
                        self.endpoint, json = { 
                            "model": self.model, "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": prompt}]}, timeout = self.llm_timeout)
                    
                    request_time = time.time() - start_time

                except requests.exceptions.ReadTimeout:
                    pass
                
                if response is None or not response.ok:
                    status = "error {}".format(response.status_code) if response is not None else "timeout"
                    logging.error("LLM responded with {}. Retrying in 10s.".format(status))
                    time.sleep(10)

            # plain text
            response = response.json()["choices"][0]["message"]["content"]

            # fix simple markup
            if "```python" in response:
                response = response[response.index("```python"):]

            response = response.replace("```python", "")
            response = response.replace("```", "")
        
        else: # provide an existing algorithm
            with open(self.data_path / "examples" / "{}.py".format(self.mock_algorithm)) as f:
                response = f.read()

        with open(self._version_path(version) / "algorithm.py", "w+") as f:
            f.write(response)

        return response, request_time

    def advance(self):
        version = self.versions

        # create the prompt
        system_prompt, prompt = self.build_prompt(version)

        # request a response
        logging.info("Requesting version {}".format(version))
        response, request_time = self.request_version(system_prompt, prompt, version)

        # execute
        logging.info("Executing version {}".format(version))
        evaluation = self.execute(response, version, request_time)

        if evaluation["status"]["algorithm"] == 0 and evaluation["status"]["simulator"] == 0:
            logging.info("Successful with objective: {}".format(evaluation["objective"]))
        else:
            logging.error("There has been an error.")

        # increase counter
        self.versions += 1

    def run(self):
        while self.maximum_versions == 0 or self.versions <= self.maximum_versions:
            self.advance()

        logging.info("Maximum versions reached!")

    def _copy(self, version: int, source: Path):
        shutil.copy(source, self._version_path(version))

    def _version_path(self, version: int):
        path = self.history_path / "{:04}".format(version)

        if not os.path.exists(path):
            os.makedirs(path)

        return path
    
import typer

def main(
    working_directory: Path = typer.Option(Path("work")),
    data_path: Path = typer.Option(Path("runtime/data")),
    image: str = "dispatching-container",
    endpoint: str = "https://llm.api.irtsystemx.org/v1/chat/completions",
    model: str = "Qwen-Next-80B",
    mock_algorithm: str | None = typer.Option(default = None),
    replay: int = 3,
    llm_timeout: int = 3600,
    algorithm_timeout: int = 900,
    log_limit: int = 100,
    maximum_versions: int = 100
):
    logging.basicConfig(level = logging.INFO)

    # prepare working directory
    if not os.path.exists(working_directory):
        os.mkdir(working_directory)

    if not data_path.exists():
        print("Data path must exist.")
        raise typer.Abort()

    Designer(
        working_directory = working_directory,
        data_path = data_path,
        image = image,
        endpoint = endpoint,
        model = model,
        mock_algorithm = mock_algorithm,
        replay = replay,
        llm_timeout = llm_timeout,
        algorithm_timeout = algorithm_timeout,
        log_limit = log_limit,
        maximum_versions = maximum_versions
    ).run()

if __name__ == "__main__":
    typer.run(main)
