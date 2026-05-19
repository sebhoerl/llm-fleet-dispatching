FROM ubuntu:24.04

# System dependencies
RUN apt-get update && \
    apt-get install -y curl wget unzip zip gnupg ca-certificates lsb-release sudo

# Install Java
RUN curl -s https://repos.azul.com/azul-repo.key | gpg --dearmor -o /usr/share/keyrings/azul.gpg && \
    echo "deb [signed-by=/usr/share/keyrings/azul.gpg] https://repos.azul.com/zulu/deb stable main" \
    > /etc/apt/sources.list.d/zulu.list && \
    apt-get update && \
    apt-get install -y zulu25-jdk

# Update user
ARG RUN_GROUP=1000
ARG RUN_USER=1000

RUN groupmod -g ${RUN_GROUP} ubuntu || true
RUN usermod -u ${RUN_USER} -g ${RUN_GROUP} ubuntu  || true

# Prepare workspace
WORKDIR /app
RUN chown -R ubuntu:ubuntu /app

# Set up Python
COPY --chown=ubuntu:ubuntu setup_uv.sh data/pyproject.toml data/uv.lock /app/
ADD --chown=ubuntu:ubuntu https://astral.sh/uv/install.sh /app/uv-installer.sh

# Setup Python
RUN sudo -u ubuntu bash setup_uv.sh

# Copy runtime code
COPY --chown=ubuntu:ubuntu runner.py runner.sh /app/

# Command
CMD sudo -u ubuntu bash runner.sh
