# ADR-0006 — AWS SAM as the infrastructure-as-code tool

Status: Accepted (planning phase) · Date: pre-event planning · Owner: D

## Context

The stack spans six Lambdas, six DynamoDB tables, a state machine, an HTTP API, IAM roles, and a hosted web app. The definition of done requires one-command deploy reproducible from the README alone (test 7). Options: raw CloudFormation, CDK, SAM, Terraform, or console clicking.

## Decision

Use AWS SAM (`template.yaml`) for all AWS resources: single-file declarative template with SAM's Lambda-centric resource abstractions, deployed via `sam build && sam deploy`. Console is for reading only; any resource not in the template does not exist.

## Consequences

- Clean-deploy test 7 is tractable; the repo is the whole stack.
- Local iteration story aligns with the team's Lambda-first split.
- Costs: SAM/CloudFormation property spellings and the state-machine-definition substitution mechanism must be verified while writing the template (VERIFY-6); state-machine ASL is kept as a JSON artifact with substitutions, not hand-escaped inside YAML.
- Amplify Hosting's exact flow for a Vite SPA is resolved at Day 2 evening latest (VERIFY-8) — no improvised hosting on camera.
