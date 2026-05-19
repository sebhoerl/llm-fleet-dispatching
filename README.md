# LLM-based dispatching algorithm designer

This repositroy contains an iterative process that lets an LLM iteratively improve a fleet dispatching algorithm. The algorithm is tested using an agent-based transport simulation.

## Prerequisites

- You need to have `docker` installed on your system. The dispatching code and simulations are run inside a container for security.
- You need to have Java (25+) and Maven installed on your system to build the simulator executables (based on MATSim): [matsim-remote-drt](https://github.com/sebhoerl/matsim-remote-drt)
- You need to have `uv` installed on your system for Python dependency management.

## Preparation

There is a script in `runtime/preparation.sh`. It will:
- Clone the simulator and build it using Maven
- Assemble all relevant files for the simulator and the container
- Build the Docker container with the simulator included

The Docker container will be called `dispatching-container`. **Important:** In order for the container to write the output files, it must internally run with the same user and group IDs as the host user. For that, the `preparation.sh` script passes these IDs when building the conainter. This means that when changing the system or when switching to a different user, the container must be rebuilt!

To perform the preparation, call:

```bash
bash prepare_runtime.sh
```

## Running the designer

After that, running the designer is easy:

```bash
uv run designer.py
```

You can change the working directory, the model and even the LLM endpoint via command line arguments. Call `uv run designer.py --help` for that.
