# Maintainer notes (not part of the behaviour description):
# - `spec-kitty upgrade` runs the converging step of `spec-kitty init` and commits what it
#   changed (ADR 2026-12-30-1). The step decides from the files and keeps no record, so
#   these scenarios describe its consumer OUTCOMES: a re-run changes nothing, and a clone
#   gains its own local git setup (the merge-driver settings in this clone's git config,
#   which no commit carries).
# - "finishes the job when re-run": the project is set up before it has a git repository,
#   so its local git setup cannot be in place yet. The first upgrade may commit; only the
#   re-run must commit nothing, so the repository state is recorded between the two runs.
# - The scenarios that drove `spec-kitty migrate ledger` went with that command.
# - Steps follow Arrange / Assume / Act / Assert; see tests/scenarios/README.md.
#   This folder carries no PROMISES.md and uses the untagged-gating style of
#   upgrade.feature; these scenarios therefore carry no @promise tag (operator
#   ruling, 2026-10-17).

Feature: Upgrade runs exactly the setup work a project still needs
  As a developer who already adopted Spec Kitty
  I want `spec-kitty upgrade` to run only the setup work my project has not yet had, in a
  dependable order, and to tell me what ran
  So that re-running is safe, a teammate's fresh clone gains its own local setup, and I can
  see and trust what has been done

  Scenario: Upgrading a project that is already current changes nothing
    Given an existing git repository with commit history
    And a project already set up with Spec Kitty for the agents "claude"
    And every change in the project is committed
    And the folder ".claude/skills" is present
    And the repository has at least one commit
    When I run "spec-kitty upgrade --yes"
    And I run "spec-kitty upgrade --yes"
    Then the command succeeds
    And the repository has no new commits
    And the repository HEAD is unchanged
    And the folder ".claude/skills" is unchanged
    And the folder ".claude/skills" is not empty

  Scenario: A tracked refresh that already arrived with the pull is not redone
    Given an existing git repository with commit history
    And a project already set up with Spec Kitty for the agents "claude"
    And the file ".gitignore" is present
    And every change in the project is committed
    And the repository has at least one commit
    When I run "spec-kitty upgrade --yes"
    Then the command succeeds
    And the file ".gitignore" is unchanged
    And the folder ".claude/skills" exists
    And the repository has no new commits

  Scenario: An interrupted upgrade finishes the job when re-run
    Given a project already set up with Spec Kitty for the agents "claude"
    And a setup step the project declares but has not recorded as run
    When I run "spec-kitty upgrade --yes"
    Then the command succeeds
    And the previously pending setup step has taken effect
    And the repository has at least one commit
    When I run "spec-kitty upgrade --yes"
    Then the command succeeds
    And the repository has no new commits

  Scenario: A teammate's clone gets its own local git setup even though the project was already set up elsewhere
    Given a freshly pulled clone whose shared records show its local git setup ran but whose own local git state is missing
    When I run "spec-kitty upgrade --yes"
    Then the command succeeds
    And this clone's own local git setup is in place

  Scenario: Re-running upgrade on a clone that already has its local setup changes nothing further
    Given a freshly pulled clone whose shared records show its local git setup ran but whose own local git state is missing
    When I run "spec-kitty upgrade --yes"
    And I run "spec-kitty upgrade --yes"
    Then the command succeeds
    And this clone's own local git setup is in place
    And the repository has no new commits
    And the working tree has no uncommitted changes

# - The first two scenarios were @wip @defect:6416 (#6369): they landed gating without ever
#   running and were red on the 2026-10-18 nightly, because a just-initialized project's first
#   upgrade committed a .gitattributes merge-driver line init never wrote. #6416 made init write
#   every merge-driver line, and gave both scenarios the Arrange steps their
#   Asserts compare against: the recorded repository state, and the ".claude/skills" folder.
# The acceptance-jvm steps these scenarios bind (all of them gate the nightly):
#   Arrange (Given):
#     - "a setup step the project declares but has not recorded as run"
#     - "a freshly pulled clone whose shared records show its local git setup ran
#        but whose own local git state is missing"
#   Assert (Then):
#     - "the previously pending setup step has taken effect"
#     - "this clone's own local git setup is in place"
