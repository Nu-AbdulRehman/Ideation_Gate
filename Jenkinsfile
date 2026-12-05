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
      // One image per module, tagged with the commit (never `latest`).
      steps { sh 'scripts/build_images.sh "$TAG"' }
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
          sh 'scripts/create_secrets.sh >/dev/null 2>&1 || true'   // only when the keys are in the environment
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
          sh 'scripts/smoke_test.sh http://host.docker.internal:8080'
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
    failure { echo "Pipeline failed at ${env.STAGE_NAME}: nothing was promoted past it." }
    success { echo "Deployed ${env.TAG} to the dev cluster." }
  }
}
