# Jenkins for delivery (M14 design §4, G§8.2): LTS + docker CLI + kubectl + kustomize + k3d.
# It builds images through the host's Docker socket and deploys to the dev cluster through the
# `kubeconfig-dev` credential. No secret is baked in: JCasC reads them from files under
# /run/secrets at start (CLAUDE.md §1.1).
FROM jenkins/jenkins:2.541.1-lts-jdk21
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg python3 python3-venv \
 && install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
 && echo "deb [signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $(. /etc/os-release && echo $VERSION_CODENAME) stable" > /etc/apt/sources.list.d/docker.list \
 && apt-get update && apt-get install -y --no-install-recommends docker-ce-cli=5:29.10.1-1~debian.13~trixie docker-buildx-plugin=0.39.1-1~debian.13~trixie \
 && rm -rf /var/lib/apt/lists/*
ARG KUBECTL_VERSION=v1.35.5
ARG K3D_VERSION=v5.9.0
# Trivy: the same version CI pins (pr-checks.yml).
ARG TRIVY_VERSION=v0.77.0
RUN curl -fsSL -o /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
 && chmod +x /usr/local/bin/kubectl \
 && curl -fsSL -o /usr/local/bin/k3d "https://github.com/k3d-io/k3d/releases/download/${K3D_VERSION}/k3d-linux-amd64" \
 && chmod +x /usr/local/bin/k3d \
 && curl -sfL https://raw.githubusercontent.com/aquasecurity/trivy/${TRIVY_VERSION}/contrib/install.sh \
    | sh -s -- -b /usr/local/bin ${TRIVY_VERSION}
USER jenkins
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY casc.yaml /usr/share/jenkins/ref/casc.yaml
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/ref/casc.yaml JAVA_OPTS="-Djenkins.install.runSetupWizard=false"
