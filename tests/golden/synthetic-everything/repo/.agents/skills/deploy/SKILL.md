---
name: deploy
description: >-
  Deploy to an environment
argument-hint: [environment]
disable-model-invocation: true
allowed-tools: Bash(./deploy.sh *)
---
Current branch: !`git branch --show-current`

Deploy $ARGUMENTS with ./deploy.sh $0.
