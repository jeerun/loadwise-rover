# Contribute one verifiable change

Use English in source, documentation, GitHub issues, pull requests, reviews and submission materials.

Choose an [open role issue](https://github.com/jeerun/loadwise-rover/issues). Agree on owned files, dependencies and acceptance checks with the relevant role in [team onboarding](docs/TEAM_ONBOARDING.md). Work in a separate clone. Replace the example branch name with the task you picked.

```sh
git status --short
git switch main
git pull --ff-only
git switch -c feat/target-proof
```

Follow [setup](docs/SETUP.md) and run the affected module's checks. Keep the original v0.1 CLI stable. Coordinate wire changes with the integration owner and both peers. Capture source revision, parameters, versions, real outputs and failures. Keep measurements labeled with execution environment and time domain.

Stage the intended paths, commit and push with `git push -u origin HEAD`. Open one pull request per task against main. The template asks for commands, outcomes and next action. The module reviewer checks behavior and evidence. Integration reviews protocol changes and CI. Each contributor uses their own Git identity. Project commits from this kickoff use a repository-local development identity and Codex assistance.

Keep SDK binaries, images, account exports, credentials and personal registration material outside the repository. The owner identifies collaborators and authorizes any public release or submission.
