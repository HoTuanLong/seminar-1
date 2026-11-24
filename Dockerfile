# amd64: many pinned BugsInPy dependencies only ship x86_64 wheels
FROM --platform=linux/amd64 ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
        openjdk-11-jdk-headless git subversion perl cpanminus make build-essential \
        curl wget unzip bzip2 ca-certificates tzdata dos2unix \
        python3 python3-pip python3-venv \
        libxml2-dev libxslt1-dev zlib1g-dev libjpeg-dev libfreetype6-dev libpng-dev \
        libffi-dev libssl-dev libbz2-dev liblzma-dev libsqlite3-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY benchmarks/defects4j/cpanfile /tmp/cpanfile
RUN cd /tmp && cpanm --notest --installdeps . && rm -rf /root/.cpanm /tmp/cpanfile

RUN pip3 install --no-cache-dir pytest==8.3.3 pytest-timeout==2.3.1

# exact Python versions from BugsInPy bug.info; main channel covers releases conda-forge lacks
RUN export MAMBA_ROOT_PREFIX=/opt/mamba && curl -fsSL -o /usr/local/bin/micromamba \
        https://github.com/mamba-org/micromamba-releases/releases/download/1.5.10-0/micromamba-linux-64 \
    && chmod +x /usr/local/bin/micromamba \
    && for v in 3.6.9 3.7.0 3.7.3 3.7.4 3.7.7 3.8.1 3.8.3; do \
         micromamba create -y -q -p /opt/py/$v -c conda-forge python=$v pip \
         || micromamba create -y -q -p /opt/py/$v --override-channels \
              -c https://repo.anaconda.com/pkgs/main python=$v pip \
         || exit 1; \
       done \
    && micromamba clean -a -y -q

ENV JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64
ENV PATH=/benchmarks/defects4j/framework/bin:/benchmarks/BugsInPy/framework/bin:$PATH
RUN git config --system --add safe.directory '*'

WORKDIR /work
