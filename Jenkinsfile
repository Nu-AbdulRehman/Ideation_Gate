// Delivery pipeline (G§8.2, M14 design §4). Merged `main` is built, pushed to GHCR and deployed
// to the dev cluster. A failing stage stops the pipeline and nothing is promoted: no stage is
// skipped, retried until green or marked unstable (CLAUDE.md §1.18).
pipeline {
  agent any
  options { timestamps(); timeout(time: 60, unit: 'MINUTES'); disableConcurrentBuilds() }
  triggers {
    pollSCM('H/2 * * * *')   // merged main, every 2 minutes
    cron('H 2 * * *')        // nightly: the same pipeline plus the evaluation stage
  }
  environment {
    REGISTRY = 'ghcr.io/nu-abdulrehman/'
    NS = 'idea-validator'
  }
  stages {
    stage('Checkout') {
      steps {
        checkout scm
        script {
          env.TAG = sh(returnStdout: true, script: 'git rev-parse --short=7 HEAD').trim()
          currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.TAG}"
        }
      }
    }
    stage('Build') {
      // One image per module, tagged with the commit (never `latest`), and scanned: CI scanned
      // the PR head, but this is the merge commit (G§4.4). A CRITICAL finding fails the build.
      steps { sh 'scripts/build_images.sh "$TAG" --scan' }
    }
    stage('Push') {
      steps {
        withCredentials([usernamePassword(credentialsId: 'ghcr-token',
                                          usernameVariable: 'GHCR_USER', passwordVariable: 'GHCR_TOKEN')]) {
          sh 'echo "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin'
          sh 'scripts/push_images.sh "$TAG" "$REGISTRY"'
        }
      }
      post { always { sh 'docker logout ghcr.io || true' } }
    }
    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-dev', variable: 'KUBECONFIG')]) {
          // The cluster's secrets are created once by hand (scripts/create_secrets.sh). A missing
          // one fails here, with its name, instead of surfacing as a crash loop later (§1.18).
          sh 'kubectl get secret db-credentials jwt llm-keys source-keys -n "$NS"'
          // GHCR packages are private: the pods pull with this secret (the dev overlay names it).
          withCredentials([usernamePassword(credentialsId: 'ghcr-token',
                                            usernameVariable: 'GHCR_USER', passwordVariable: 'GHCR_TOKEN')]) {
            sh '''
              kubectl create secret docker-registry ghcr-pull --docker-server=ghcr.io \\
                --docker-username="$GHCR_USER" --docker-password="$GHCR_TOKEN" \\
                -n "$NS" --dry-run=client -o yaml | kubectl apply -f -
            '''
          }
          sh 'scripts/deploy.sh dev "$TAG" "$REGISTRY"'
        }
      }
    }
    stage('Rollout') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-dev', variable: 'KUBECONFIG')]) {
          sh '''
            for d in $(kubectl get deploy -n "$NS" -o name); do
              kubectl rollout status "$d" -n "$NS" --timeout=180s
            done
          '''
        }
      }
    }
    stage('Smoke') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-dev', variable: 'KUBECONFIG')]) {
          // Jenkins is on the k3d network, so it reaches the cluster's load balancer by name.
          sh 'scripts/smoke_test.sh http://k3d-ideagate-serverlb:80'
        }
      }
    }
    stage('Eval (nightly)') {
      when { triggeredBy 'TimerTrigger' }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig-dev', variable: 'KUBECONFIG')]) {
          sh 'scripts/check_eval.sh'
        }
      }
    }
  }
  post {
    failure {
      echo "Pipeline failed at ${env.STAGE_NAME}: nothing was promoted past it."
      script {
        // After a failed deploy, rollout or smoke test, put the previous ReplicaSets back
        // (maxUnavailable: 0 kept them serving, so this returns the dev cluster to what ran).
        if (env.STAGE_NAME in ['Deploy', 'Rollout', 'Smoke']) {
          withCredentials([file(credentialsId: 'kubeconfig-dev', variable: 'KUBECONFIG')]) {
            sh '''
              for d in $(kubectl get deploy -n "$NS" -o name); do
                kubectl rollout undo "$d" -n "$NS" || echo "no previous revision for $d"
              done
            '''
          }
        }
      }
    }
    success { echo "Deployed ${env.TAG} to the dev cluster." }
  }
}
